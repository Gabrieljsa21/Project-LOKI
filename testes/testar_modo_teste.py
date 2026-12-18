# -*- coding: utf-8 -*-
"""Processo em teste (`QT_QPA_PLATFORM=offscreen`) não usa recurso da sessão
real (0.4.2): não abre a porta 8771 do SIREN nem grava no log do
ecossistema. Antes, a suíte e o `testar_mascot_protocolo` da GAIA disputavam
a porta com o LOKI de verdade e enchiam o log dele de travadas de teste."""
import logging
import os
import sys

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["LOKI_SEM_ICONE_BANDEJA"] = "1"
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])
app.setQuitOnLastWindowClosed(False)

from mascot import process_main, registro

_falhas = []


def checar(nome, condicao, detalhe=""):
    if condicao:
        print(f"PASS: {nome}")
    else:
        print(f"FAIL: {nome} {detalhe}")
        _falhas.append(nome)


checar("offscreen conta como teste", process_main.em_teste())

mascot_app = process_main.MascotApp()
receptor = mascot_app.playback_receiver
checar("em teste o receptor do SIREN não abre a porta",
       receptor._socket is None and receptor._thread is None)

saida_antes = sys.stdout
process_main.configurar_log()
raiz = logging.getLogger()
arquivos = [h for h in raiz.handlers if isinstance(h, registro.ArquivoDoDia)]
checar("em teste o log não vai para o arquivo do dia", not arquivos, raiz.handlers)
checar("em teste o print continua no console", sys.stdout is saida_antes)

receptor.encerrar()
print(f"\n{'OK' if not _falhas else 'FALHOU'}: {len(_falhas)} falha(s)")
sys.exit(1 if _falhas else 0)
