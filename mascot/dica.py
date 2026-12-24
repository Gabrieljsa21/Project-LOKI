# componente: dica-qt v3 (fonte: Project-GAIA/componentes/dica.py; atualizar com scripts/componentes.py)
"""Balão das dicas (hover) nas janelas Qt do ecossistema, no lugar do QToolTip.

O QToolTip põe o texto inteiro numa linha só, numa tarja preta que atravessa a tela.
Aqui o texto quebra em até 360 px, o fundo é mais claro que a janela e uma seta aponta
de onde a dica saiu (modelos 2, 4 e 5 escolhidos pelo usuário em 2026-12-24).

- `instalar()`, uma vez, antes de montar as janelas: todo `setToolTip` passa a abrir
  este balão. Nada muda em quem já chama `setToolTip`.
- `mostrar(texto, area)` e `esconder()`: para widget que desenha os próprios itens;
  `area` é o QRect global do item.

Toda dica tem título em dourado (pedido do usuário em 2026-12-24). As marcas, as mesmas de `dica.js`:
    # Título                 primeira linha; sem a marca, vira título a dica curta de uma
                             linha só e a primeira linha curta de uma dica com várias
    - Escolha: explicação    uma por linha; fica em dourado a escolhida no campo ao lado
                             ou, em interruptor, Ligado ou Desligado
Dica com `<br>` ou que começa com uma tag HTML sai como está. Item de menu com
`setToolTipsVisible(True)` também usa o balão. Dica de item de lista ou tabela (ToolTipRole)
continua no QToolTip, que segue o QSS do projeto.

Componente do ecossistema (`Project-GAIA/docs/COMPONENTES.md`): cópia idêntica em cada
projeto; mudança se faz na fonte e se espalha com `scripts/componentes.py`.
"""
import html
import math
import re

import shiboken6
from PySide6.QtCore import QEvent, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QFont, QGuiApplication, QPainter, QPainterPath, QPen, QTextDocument, QTextOption
from PySide6.QtWidgets import QCheckBox, QComboBox, QMenu, QWidget

COR_FUNDO, COR_BORDA = "#28282c", "#44444b"
COR_TEXTO, COR_FRACA, COR_TITULO = "#f1efe9", "#c9c7c2", "#d4af6a"
LARGURA_TEXTO = 328           # com o respiro, 360 px de balão: uns 52 caracteres por linha
TITULO_MAXIMO = 45            # letras; linha maior que isso é texto, não título
RESPIRO_X, RESPIRO_Y = 16, 12
SETA = 7                      # altura; a base tem o dobro
SOMBRA = 10                   # margem em volta do balão onde a sombra é pintada
RAIO = 10
DISTANCIA = 4                 # entre a ponta da seta e o alvo
ESPERA_ABRIR_MS = 300
CONFERIR_MS = 150             # com o balão aberto, de quanto em quanto se olha onde está o mouse
ALVO_GRANDE = (320, 60)       # maior que isso, o balão aponta para o mouse e não para o meio do widget

_HTML = re.compile(r"\s*<(html|qt|b|i|p|div|span|table)\b|.*<br\b", re.S)
_ESCOLHA = re.compile(r"^- ([^:]{1,40}): (.+)$")


def _e_titulo(linha):
    return len(linha) <= TITULO_MAXIMO and not linha.startswith(("- ", "• ", "! ")) and not linha.endswith((".", ",", ";", ":"))


def interpretar(texto):
    """(título, texto corrido, [(escolha, explicação)]) de uma dica escrita com as marcas."""
    linhas = texto.strip().split("\n")
    titulo = ""
    if linhas[0].startswith("# ") or _e_titulo(linhas[0]):
        titulo = linhas.pop(0).removeprefix("# ").strip()
    achadas = [_ESCOLHA.match(linha) for linha in linhas]
    return (titulo, "\n".join(linha for linha, e in zip(linhas, achadas) if not e).strip(),
            [e.groups() for e in achadas if e])


def _html(texto, atuais=()):
    if _HTML.match(texto):
        return texto
    titulo, corrido, escolhas = interpretar(texto)
    partes = []
    if titulo:
        partes.append(f'<div style="color:{COR_TITULO}; font-weight:600; margin-bottom:{4 if corrido or escolhas else 0}px">{html.escape(titulo)}</div>')
    if corrido:
        partes.append(f'<div style="margin-bottom:{4 if escolhas else 0}px">'
                      f"{html.escape(corrido).replace(chr(10), '<br>')}</div>")
    if escolhas:
        linhas = "".join(
            f'<tr><td style="padding:5px 12px 0 0; font-weight:600; color:{COR_TITULO if nome in atuais else COR_TEXTO}">'
            f'{html.escape(nome).replace(" ", "&nbsp;")}</td>'
            f'<td style="padding-top:5px; color:{COR_FRACA}">{html.escape(explicacao)}</td></tr>' for nome, explicacao in escolhas)
        partes.append(f'<table cellspacing="0" cellpadding="0">{linhas}</table>')
    return "".join(partes)


class _Balao(QWidget):
    def __init__(self):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint
                         | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self._doc = QTextDocument(self)
        self._doc.setDocumentMargin(0)
        fonte = QFont("Segoe UI")
        fonte.setPixelSize(14)
        self._doc.setDefaultFont(fonte)
        opcao = QTextOption()
        opcao.setWrapMode(QTextOption.WrapAtWordBoundaryOrAnywhere)
        self._doc.setDefaultTextOption(opcao)
        self._seta_x, self._embaixo = 0, True
        self._surgir = QPropertyAnimation(self, b"windowOpacity", self)
        self._surgir.setDuration(120)
        self._surgir.setStartValue(0.0)
        self._surgir.setEndValue(1.0)

    def abrir(self, conteudo, area):
        self._doc.setHtml(f'<div style="color:{COR_TEXTO}">{conteudo}</div>')
        self._doc.setTextWidth(LARGURA_TEXTO)
        self._equilibrar()
        largura = math.ceil(self._doc.size().width()) + 2 * RESPIRO_X
        altura = math.ceil(self._doc.size().height()) + 2 * RESPIRO_Y
        centro = area.center()
        tela = (QGuiApplication.screenAt(centro) or QGuiApplication.primaryScreen()).availableGeometry()
        x = max(tela.left() + 8, min(centro.x() - 24 - RAIO, tela.right() - 8 - largura))
        self._embaixo = area.bottom() + DISTANCIA + SETA + altura <= tela.bottom()
        y = area.bottom() + DISTANCIA + SETA if self._embaixo else area.top() - DISTANCIA - SETA - altura
        y = max(tela.top(), y)
        self._seta_x = max(RAIO + SETA, min(centro.x() - x, largura - RAIO - SETA))
        ja_aberto = self.isVisible()
        self.setGeometry(x - SOMBRA, y - SOMBRA, largura + 2 * SOMBRA, altura + 2 * SOMBRA)
        self.update()
        if not ja_aberto:
            self.setWindowOpacity(0.0)
            self.show()
            self._surgir.start()

    def _equilibrar(self):
        """A menor largura com o mesmo número de linhas: nenhuma palavra sobra sozinha no fim."""
        altura = self._doc.size().height()
        maior = min(LARGURA_TEXTO, math.ceil(self._doc.idealWidth()))
        menor = 0
        while maior - menor > 4:
            meio = (menor + maior) // 2
            self._doc.setTextWidth(meio)
            if self._doc.size().height() > altura or self._doc.idealWidth() > meio:
                menor = meio
            else:
                maior = meio
        self._doc.setTextWidth(maior)

    def area_do_balao(self):
        return self.geometry().adjusted(SOMBRA, SOMBRA, -SOMBRA, -SOMBRA)

    def paintEvent(self, _evento):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(SOMBRA + .5, SOMBRA + .5, -SOMBRA - .5, -SOMBRA - .5)
        forma, seta = QPainterPath(), QPainterPath()
        forma.addRoundedRect(r, RAIO, RAIO)
        base, x = (r.top(), r.left() + self._seta_x) if self._embaixo else (r.bottom(), r.left() + self._seta_x)
        para_fora = -1 if self._embaixo else 1
        seta.moveTo(QPointF(x - SETA, base - para_fora))
        seta.lineTo(QPointF(x, base + para_fora * SETA))
        seta.lineTo(QPointF(x + SETA, base - para_fora))
        seta.closeSubpath()
        forma = forma.united(seta)
        p.setBrush(Qt.NoBrush)
        for passo in range(SOMBRA, 0, -1):
            p.setPen(QPen(QColor(0, 0, 0, 7), 2 * passo, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPath(forma)
        p.setPen(QPen(QColor(COR_BORDA), 1))
        p.setBrush(QColor(COR_FUNDO))
        p.drawPath(forma)
        p.translate(SOMBRA + RESPIRO_X, SOMBRA + RESPIRO_Y)
        self._doc.drawContents(p)


class _Dicas(QObject):
    """Um balão só para o programa inteiro e o filtro dos widgets que têm dica."""

    def __init__(self):
        super().__init__()
        self._balao = None
        self._alvo = None            # widget dono do balão aberto (None em `mostrar`)
        self._area = QRect()
        self._fora = 0               # leituras seguidas com o mouse longe
        self._esperando = None
        self._abrir = QTimer(self, singleShot=True, interval=ESPERA_ABRIR_MS, timeout=self._abrir_esperado)
        self._conferir = QTimer(self, interval=CONFERIR_MS, timeout=self._conferir_mouse)

    def eventFilter(self, widget, evento):
        tipo = evento.type()
        if tipo == QEvent.ToolTip and isinstance(widget, QMenu) and widget.toolTipsVisible():
            self._do_menu(widget, evento.pos())
            return True
        if tipo == QEvent.ToolTip:
            if not widget.toolTip():
                return False
            self.abrir_de(widget)
            return True
        if tipo == QEvent.Enter:
            if widget.toolTip():
                self._esperando = widget
                self._abrir.start()
        elif tipo == QEvent.Leave:
            self._cancelar(widget)
        elif tipo in (QEvent.MouseButtonPress, QEvent.Wheel, QEvent.Hide):
            self._cancelar(widget)
            if self._alvo is widget:
                self.esconder()
        return False

    def _do_menu(self, menu, pos):
        acao = menu.actionAt(pos)
        if acao is None or acao.toolTip() == acao.text().replace("&", ""):    # sem dica, o Qt devolve o rótulo
            self.esconder()
            return
        area = menu.actionGeometry(acao)
        area.moveTopLeft(menu.mapToGlobal(area.topLeft()))
        self._mostrar(acao.toolTip(), area, area)

    def _cancelar(self, widget):
        if self._esperando is widget:
            self._esperando = None
            self._abrir.stop()

    def _abrir_esperado(self):
        widget, self._esperando = self._esperando, None
        if widget is not None and shiboken6.isValid(widget) and widget.isVisible():
            self.abrir_de(widget)

    def abrir_de(self, widget):
        """Balão do widget, apontando para o meio dele ou, se ele é grande, para o mouse."""
        if self._alvo is widget and self.aberto():
            return
        area = QRect(widget.mapToGlobal(QPoint(0, 0)), widget.size())
        ancora = area
        if widget.width() > ALVO_GRANDE[0] or widget.height() > ALVO_GRANDE[1]:
            mouse = QCursor.pos()
            ancora = QRect(mouse.x() - 4, mouse.y() - 4, 8, 24)     # 24: abaixo da ponta do cursor
        self._mostrar(widget.toolTip(), ancora, area, widget)

    def _mostrar(self, texto, ancora, area, widget=None):
        if not texto.strip():
            self.esconder()
            return
        self._balao = self._balao or _Balao()
        self._alvo, self._area, self._fora = widget, area, 0
        self._balao.abrir(_html(texto, _escolhas_atuais(widget)), ancora)
        self._conferir.start()

    def texto_mudou(self, widget):
        if self._alvo is widget and self.aberto():
            self._alvo = None
            self.abrir_de(widget)

    def aberto(self):
        return self._balao is not None and self._balao.isVisible()

    def _conferir_mouse(self):
        """Fica aberto com o mouse no alvo ou sobre o próprio balão. Clique em qualquer
        lugar fecha: o balão deixa o clique passar para o que está embaixo."""
        sumiu = self._alvo is not None and (not shiboken6.isValid(self._alvo) or not self._alvo.isVisible())
        mouse = QCursor.pos()
        dentro = self._area.contains(mouse) or self._balao.area_do_balao().contains(mouse)
        self._fora = 0 if dentro else self._fora + 1
        if sumiu or self._fora >= 2 or QGuiApplication.mouseButtons() != Qt.NoButton:
            self.esconder()

    def esconder(self):
        self._conferir.stop()
        self._alvo = None
        if self._balao is not None:
            self._balao.hide()


def _escolhas_atuais(widget):
    """Textos escolhidos nos campos que estão na mesma linha do ⓘ, ou no próprio widget."""
    if widget is None:
        return ()
    linha, pai = widget.geometry(), widget.parentWidget()
    vizinhos = [widget] if pai is None or isinstance(widget, QCheckBox) else [
        c for tipo in (QComboBox, QCheckBox) for c in pai.findChildren(tipo, options=Qt.FindDirectChildrenOnly)
        if c.geometry().top() <= linha.center().y() <= c.geometry().bottom()]
    campos = {c.currentText() for c in vizinhos if isinstance(c, QComboBox)}
    return campos or {"Ligado" if c.isChecked() else "Desligado" for c in vizinhos if isinstance(c, QCheckBox)}


_dicas = None
_set_tooltip_do_qt = QWidget.setToolTip
_set_dicas_visiveis_do_qt = QMenu.setToolTipsVisible


def _set_tooltip(widget, texto):
    _set_tooltip_do_qt(widget, texto)
    if texto:
        widget.removeEventFilter(_dicas)      # sem isso, cada troca de texto somaria um filtro
        widget.installEventFilter(_dicas)
    _dicas.texto_mudou(widget)


def _set_dicas_visiveis(menu, visiveis):
    _set_dicas_visiveis_do_qt(menu, visiveis)
    menu.removeEventFilter(_dicas)
    if visiveis:
        menu.installEventFilter(_dicas)


def _garantir():
    global _dicas
    if _dicas is None:
        _dicas = _Dicas()
    return _dicas


def instalar():
    """Troca o `setToolTip` de todos os widgets. O filtro fica só em quem tem dica: um
    filtro no QApplication passaria pelo Python cada evento do programa, até os de animação."""
    _garantir()
    QWidget.setToolTip = _set_tooltip
    QMenu.setToolTipsVisible = _set_dicas_visiveis


def mostrar(texto, area):
    _garantir()._mostrar(texto, area, area)


def esconder():
    if _dicas is not None:
        _dicas.esconder()
