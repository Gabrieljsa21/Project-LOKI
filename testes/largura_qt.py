# componente: largura-qt v2
"""Mede o que uma janela Qt corta na lateral, sobrepõe ou só mostra rolando para o lado (regra "Tudo cabe na largura").

Uso no teste do projeto: `medir(janela)` passa por todas as abas na menor largura que a janela aceita e devolve
{aba: [cortes]}, vazio quando está tudo certo. Texto encurtado com reticências vale quando o hover traz ele inteiro.

O modo `offscreen` do Qt não tem fontes e mede o texto com o dobro da largura: o teste carrega a Segoe UI antes
(`carregar_fonte`) ou usa `QT_QPA_PLATFORM=windows`, que aqui não mostra janela nenhuma (`WA_DontShowOnScreen`)."""
import os
import re
from pathlib import Path

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QFontDatabase, QTextDocumentFragment
from PySide6.QtWidgets import (QAbstractButton, QAbstractItemView, QAbstractScrollArea, QApplication, QComboBox,
                               QLabel, QTableWidget, QTabBar, QTabWidget, QTreeWidget, QWidget)


def carregar_fonte() -> bool:
    """Segoe UI para o modo `offscreen`; False fora do Windows (aí a medida não vale)."""
    pasta = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    return all([QFontDatabase.addApplicationFont(str(pasta / f)) >= 0
                for f in ("segoeui.ttf", "segoeuib.ttf") if (pasta / f).exists()] or [False])


def assentar() -> None:
    for _ in range(4):
        QApplication.processEvents()
        QApplication.sendPostedEvents(None, QEvent.DeferredDelete)


def _limpo(texto: str) -> str:
    """Só as letras: sem marcação de HTML e sem o caractere que marca o lugar de uma imagem."""
    if re.search(r"<\w+[^>]*>|&\w+;", texto):
        texto = QTextDocumentFragment.fromHtml(texto).toPlainText()
    return texto.replace("\ufffc", "")


def _texto(rotulo: QLabel) -> str:
    """O que o rótulo desenha: o `text()` do `RotuloQuebravel` (kit-qt) esconde os pontos onde ele quebra linha."""
    return _limpo(QLabel.text(rotulo)).replace("\u200b", " ")


def _no_hover(texto: str, dica: str) -> bool:
    return bool(texto) and _limpo(texto).strip().rstrip("…") in _limpo(dica)


def _palavras_no_hover(texto: str, dica: str) -> bool:
    """Célula encurtada: a dica pode contar o mesmo com outra ordem ou mais detalhe."""
    palavras, dica = re.findall(r"[^\W\d_]{3,}", texto), _limpo(dica)
    return bool(palavras) and all(p in dica for p in palavras)


def _celulas(lista) -> list[str]:
    """Textos de tabela ou árvore encurtados pela coluna e sem o texto inteiro no hover."""
    achados = []

    def ver(texto: str, dica: str, coluna: int, recuo: int, icone: bool, metricas) -> None:
        sobra = lista.columnWidth(coluna) - recuo - (lista.iconSize().width() if icone and lista.iconSize().isValid()
                                                     else 16 if icone else 0) - 6
        if texto and metricas.horizontalAdvance(texto) > sobra and not _palavras_no_hover(texto, dica):
            achados.append(f"célula cortada: {texto[:60]!r}")

    if isinstance(lista, QTableWidget):
        for i in range(lista.rowCount()):
            for c in range(lista.columnCount()):
                item = lista.item(i, c)
                if item and not lista.isColumnHidden(c) and not lista.isRowHidden(i) and lista.columnSpan(i, c) == 1:
                    ver(item.text(), item.toolTip(), c, 0, not item.icon().isNull(), lista.fontMetrics())
    elif isinstance(lista, QTreeWidget):
        fila = [(lista.topLevelItem(i), 1) for i in range(lista.topLevelItemCount())]
        while fila:
            item, nivel = fila.pop()
            for c in range(lista.columnCount()):
                if not lista.isColumnHidden(c) and not item.isHidden() and not lista.wordWrap() \
                        and not (c == 0 and item.isFirstColumnSpanned()):
                    ver(item.text(c), item.toolTip(c), c, lista.indentation() * nivel if c == 0 else 0,
                        not item.icon(c).isNull(), lista.fontMetrics())
            fila += [(item.child(k), nivel + 1) for k in range(item.childCount())]
    return achados


def cortes(janela: QWidget) -> list[str]:
    """O que não aparece inteiro na largura atual, sem rolar para o lado."""
    achados = []
    for w in janela.findChildren(QWidget):
        if not w.isVisibleTo(janela) or w.width() <= 0:
            continue
        nome, metricas = type(w).__name__, w.fontMetrics()
        if isinstance(w, QAbstractScrollArea):
            if (sobra := w.horizontalScrollBar().maximum()) > 0:
                achados.append(f"{nome} rola {sobra} px para o lado")
            if isinstance(w, QAbstractItemView):
                achados += _celulas(w)
        elif isinstance(w, QLabel) and w.text() and not _no_hover(w.text(), w.toolTip()):
            linhas = _texto(w).split() if w.wordWrap() else _texto(w).splitlines()
            maior = max(linhas, key=metricas.horizontalAdvance, default="")
            if metricas.horizontalAdvance(maior) > w.contentsRect().width() + 1:
                achados.append(f"texto cortado: {maior[:60]!r}")
            elif w.wordWrap() and w.height() < w.heightForWidth(w.width()) - 2:
                achados.append(f"última linha cortada: {_limpo(w.text())[:60]!r}")
        elif isinstance(w, QAbstractButton) and w.text() and not _no_hover(w.text(), w.toolTip()):
            maior = max(w.text().replace("&", "").splitlines(), key=metricas.horizontalAdvance, default="")
            if metricas.horizontalAdvance(maior) + (6 if len(maior) > 3 else 0) > w.width():   # 3 px de borda por lado
                achados.append(f"botão cortado: {w.text()[:60]!r}")
        elif isinstance(w, QTabBar) and sum(w.tabRect(i).width() for i in range(w.count())) > w.width() + 1:
            achados.append(f"abas não cabem: {[w.tabText(i) for i in range(w.count())]}")
        elif isinstance(w, QComboBox) and not _no_hover(w.currentText(), w.toolTip()) \
                and metricas.horizontalAdvance(w.currentText()) > w.width() - 24:
            achados.append(f"campo cortado: {w.currentText()[:60]!r}")
        pai = w.parentWidget()
        if pai is not None and not w.isWindow() and (w.x() + w.width() > pai.width() + 1 or w.x() < -1):
            achados.append(f"{nome} {str(getattr(w, 'text', str)())[:40]!r} passa da borda de {type(pai).__name__}")
        if pai is not None and pai.layout() is not None and isinstance(w, (QLabel, QAbstractButton)) and w.text():
            for v in pai.findChildren(QWidget, options=Qt.FindDirectChildrenOnly):
                junto = v.geometry().intersected(w.geometry())
                if v is not w and v.isVisibleTo(janela) and isinstance(v, (QLabel, QAbstractButton)) and v.text() \
                        and id(v) > id(w) and junto.width() > 2 and junto.height() > 2:
                    achados.append(f"sobrepostos: {_limpo(w.text())[:30]!r} e {_limpo(v.text())[:30]!r}")
    return list(dict.fromkeys(achados))


def por_aba(janela: QWidget, prefixo: str = ""):
    """Passa por todas as abas (inclusive abas dentro de abas) e dá o caminho de cada uma."""
    dentro = [janela] if isinstance(janela, QTabWidget) else []
    abas = next((a for a in dentro + janela.findChildren(QTabWidget) if a.isVisibleTo(janela)), None)
    if abas is None:
        yield prefixo
        return
    for i in range(abas.count()):
        abas.setCurrentIndex(i)
        assentar()
        yield from por_aba(abas.currentWidget(), f"{prefixo}{' / ' if prefixo else ''}{abas.tabText(i)}")


def medir(janela: QWidget, largura: int = 1, ao_medir=None) -> dict[str, list[str]]:
    """Todos os cortes da janela, por aba, na largura dada (padrão: a menor que ela aceita)."""
    if not janela.isVisible():
        janela.setAttribute(Qt.WA_DontShowOnScreen)
        janela.show()
    janela.resize(largura, janela.height())
    assentar()
    ruins = {}
    for aba in por_aba(janela):
        assentar()
        if achados := cortes(janela):
            ruins[aba] = achados
        if ao_medir:
            ao_medir(aba)
    return ruins
