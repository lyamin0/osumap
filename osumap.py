import os
import sys
import random
import threading
import time
import updater
from datetime import date, timedelta
from pathlib import Path
from queue import SimpleQueue
from PySide6.QtCore import QPointF, QLocale, QRectF, QAbstractTableModel, QModelIndex, QPropertyAnimation, QEasingCurve, QVariantAnimation, QEvent, Qt, QTimer, QSize, QUrl, QFileSystemWatcher, QSettings, QLockFile
from PySide6.QtGui import QPainter, QPainterPath, QPen, QFontDatabase, QFont, QPixmap, QDesktopServices, QColor, QIcon
from PySide6.QtWidgets import (QApplication,QMainWindow,QWidget,QLabel,QLineEdit,QPushButton,
    QVBoxLayout,QHBoxLayout,QGridLayout,QComboBox,QSpinBox,QDoubleSpinBox,QCheckBox,QTableView,
    QGraphicsOpacityEffect,QHeaderView,QAbstractItemView,QFileDialog,QMessageBox,QFrame,QStyledItemDelegate)
from PySide6.QtNetwork import QNetworkAccessManager,QNetworkRequest
import engine as e
import performance as pp
import language
from language import tr
from datetime import datetime
from PySide6.QtWidgets import QMenu, QWidgetAction

VERSION = "1.0.7"
VPN_HINT = "Если вы в России, попробуйте включить VPN и повторить попытку."



SEARCH_BATCH = 50
SCAN_LIMIT = 500
SORT_OPTIONS = [
    "По порядку", "Сначала сложные", "Сначала простые", "По BPM",
    "Больше игр", "Больше в избранном", "Сначала новые", "Сначала старые",
    "Меньше игр", "Меньше в избранном",
]
# Keep existing indices stable for previously saved settings.
HEADER_SORTS = {3: (1, 2), 4: (4, 8), 5: (5, 9), 6: (6, 7)}
FARM_SORTS = {3:"pp",8:"passes"}
CATALOG_SORTS = {
    4: "play_count:desc", 8: "play_count:asc",
    5: "favourite_count:desc", 9: "favourite_count:asc",
    6: "submitted_date:desc", 7: "submitted_date:asc",
}
ALIGN = Qt.AlignmentFlag.AlignCenter
STYLE = """
QWidget {background:#141419;color:#f9f7f5;font:500 15px 'Inter'}
QFrame#top,QFrame#basket,QFrame#filters {background:#1e1e25}
QLabel,QCheckBox,QWidget#bar {background:transparent}
QPushButton#brand {background:transparent;border:0;padding:0;font:800 30px 'Manrope';letter-spacing:-1px}
QLabel#title {font:650 23px 'Inter'}
QLabel#sub {color:#bdb9c8;font-size:13px}
QLabel#section {font:700 15px 'Inter'}
QPushButton,QLineEdit,QComboBox,QSpinBox,QDoubleSpinBox {
 border:1px solid #383840;border-radius:10px;background:#292931;padding:9px 13px;min-height:20px}
QPushButton {font-weight:650}
QPushButton:pressed {background:#443b47}
QPushButton#nav,QPushButton#link {border:0;background:transparent;color:#c4c0ce}
QPushButton#nav {border-radius:0;padding:20px 10px;border-bottom:3px solid transparent}
QPushButton#nav:checked {color:#f3b1bb;border-bottom:3px solid #f3b1bb}
QPushButton#link,QPushButton#nav:hover {color:#f3b1bb}
QPushButton#primary {background:#f3b1bb;color:#341821;border:none;padding:14px;font:650 16px 'Inter'}
QPushButton#primary:pressed {background:#e2a2ad}
QPushButton:disabled,QPushButton#primary:disabled {background:#2c2b33;border-color:#34333b;color:#928d9c}
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QDoubleSpinBox:focus {border:1px solid #f3b1bb}
QComboBox::drop-down {width:22px;border:none}
QComboBox {padding-right:26px}
QComboBox QAbstractItemView {selection-background-color:#503744}
QScrollBar:vertical {background:#1e1e25;width:9px;margin:0}
QScrollBar::handle:vertical {background:#595765;border-radius:4px;min-height:32px}
QScrollBar::sub-line:vertical,QScrollBar::add-line:vertical {height:0}
QTableView {background:#141419;border:none;outline:none}
QTableView#chosen {background:#1e1e25}
QHeaderView::section {background:#141419;color:#bbb9c6;border:0;border-bottom:1px solid #393742;padding:7px;font:650 13px 'Inter'}
QCheckBox {spacing:7px;font-size:13px}
QCheckBox::indicator {width:13px;height:13px;border:1px solid #878493;border-radius:4px;background:#282730}
QCheckBox::indicator:checked {background:#f3b1bb;border-color:#f3b1bb}
QCheckBox:checked {color:#f3b1bb}
QFrame#rule {background:#383840}
QFrame#basket {border-radius:16px;border:1px solid #303038}
QToolTip {color:#f7f6fb;background:#302f38;padding:7px;border:1px solid #494752}
QFrame#filters {border-radius:12px}
QFrame#filters QWidget#rangeGroup {background:transparent}
QHeaderView::section:horizontal {padding-left:3px;padding-right:3px}
#filters QComboBox,#filters QSpinBox,#filters QDoubleSpinBox,#filters QPushButton {padding:5px 8px;font-size:13px;border-radius:7px}
#filters QComboBox {padding-right:25px}
#filters QCheckBox {spacing:5px}
QLabel#active {font-size:13px;color:#f3b1bb}
QSpinBox#quantity {font:650 20px 'Inter';padding:9px}
"""

def label(text, name=""):
    w = QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setObjectName(name)
    return w


class Button(QPushButton):
    def __init__(self,text):
        super().__init__(text)
        self.fade = QVariantAnimation(self)
        self.fade.setDuration(125)
        self.fade.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.fade.valueChanged.connect(lambda _:self.update())

    def event(self,event):
        if event.type() in (QEvent.Enter,QEvent.Leave) and hasattr(self,"fade"):
            self.fade.stop()
            self.fade.setStartValue(self.fade.currentValue() or 0.)
            self.fade.setEndValue(1. if event.type()==QEvent.Enter else 0.)
            self.fade.start()
        return super().event(event)

    def paintEvent(self,event):
        super().paintEvent(event)
        amount = self.fade.currentValue()
        if amount and self.isEnabled() and not self.isDown():
            painter = QPainter(self)
            painter.setRenderHint(QPainter.Antialiasing)
            painter.setPen(Qt.NoPen)
            painter.setBrush(QColor(255,255,255,round(24*amount)))
            painter.drawRoundedRect(self.rect(),10,10)
            painter.end()


def button(text, fn, name=""):
    w = Button(text)
    w.setObjectName(name)
    w.clicked.connect(lambda:fn())
    w.setCursor(Qt.CursorShape.PointingHandCursor)
    return w


class Dropdown(QComboBox):
    def __init__(self):
        super().__init__()
        self.arrow = QLabel("⌄",self)
        self.arrow.setStyleSheet("background:transparent;color:#bbb9c6;font:16px 'Segoe UI Symbol'")
        self.arrow.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.arrow.setGeometry(self.width()-22,0,20,self.height()-4)


def combo(items):
    w = Dropdown()
    w.addItems(items)
    return w


def box(parent, horizontal=False, margins=0, gap=10):
    layout = QHBoxLayout(parent) if horizontal else QVBoxLayout(parent)
    layout.setContentsMargins(margins,margins,margins,margins)
    layout.setSpacing(gap)
    return layout


def row(parent,*widgets):
    layout = box(None,True)
    for w in widgets:
        if w is None:
            layout.addStretch()
        else:
            layout.addWidget(w)
    parent.addLayout(layout)
    return layout


class Stars(QDoubleSpinBox):
    def validate(self,text,pos):
        return super().validate(text.replace(",", "."),pos)

    def valueFromText(self,text):
        return super().valueFromText(text.replace(",", "."))


class UpperLimit:
    def textFromValue(self,value):
        return "∞" if value==self.maximum() else super().textFromValue(value)

    def valueFromText(self,text):
        return self.maximum() if text=="∞" else super().valueFromText(text)

    def validate(self,text,pos):
        if text=="∞":
            from PySide6.QtGui import QValidator
            return QValidator.Acceptable,text,pos
        return super().validate(text,pos)


class MaxStars(UpperLimit,Stars):
    pass


class MaxBpm(UpperLimit,QSpinBox):
    pass


class RangeSlider(QWidget):
    def __init__(self,fields,limit,changed):
        super().__init__()
        self.fields = fields
        self.limit = limit
        self.changed = changed
        self.drag = None
        self.setFixedHeight(24)
        self.setCursor(Qt.PointingHandCursor)
        for field in fields:
            field.valueChanged.connect(self.update)

    def position(self,field):
        return 9 + min(1,field.value()/self.limit)*(self.width()-18)

    def paintEvent(self,event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)
        left,right = [self.position(f) for f in self.fields]
        painter.setPen(QPen(QColor("#474551"),4,Qt.SolidLine,Qt.RoundCap))
        painter.drawLine(9,12,self.width()-9,12)
        painter.setPen(QPen(QColor("#f3b1bb"),4,Qt.SolidLine,Qt.RoundCap))
        painter.drawLine(QPointF(left,12),QPointF(right,12))
        painter.setBrush(QColor("#f3b1bb"))
        painter.setPen(QPen(QColor("#1e1e25"),1))
        for x in (left,right):
            painter.drawEllipse(QPointF(x,12),7,7)

    def mousePressEvent(self,event):
        if event.button()!=Qt.LeftButton:
            return
        x = event.position().x()
        a,b = [self.position(f) for f in self.fields]
        self.drag = int(x>=(a+b)/2)
        self.mouseMoveEvent(event)

    def mouseMoveEvent(self,event):
        if self.drag is None:
            return
        value = self.limit * max(0,min(1,(event.position().x()-9)/(self.width()-18)))
        low,high = self.fields
        if self.drag:
            value = max(value,low.value())
            if value>=self.limit:
                value = high.maximum()
        else:
            value = min(value,high.value())
        self.fields[self.drag].setValue(round(value,2) if isinstance(low,Stars) else round(value))

    def mouseReleaseEvent(self,event):
        if self.drag is not None:
            self.drag = None
            self.changed()


def number(maximum, value=0, decimals=False,upper=False):
    if upper:
        w = MaxStars() if decimals else MaxBpm()
    else:
        w = Stars() if decimals else QSpinBox()
    if decimals:
        w.setLocale(QLocale.c())
        w.setDecimals(2)
        w.setSingleStep(.25)
    w.setMaximum(maximum)
    w.setValue(value)
    w.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
    w.setAlignment(ALIGN)
    return w


def fmt(n):
    return f"{n:,}".replace(","," ")


def duration_text(value):
    return f"{value//60}:{value%60:02}"


def live_filters(parent,fields,changed):
    timer = QTimer(parent)
    timer.setSingleShot(True)
    timer.setInterval(250)
    timer.timeout.connect(changed)
    for field in fields:
        field.lineEdit().textEdited.connect(lambda _:timer.start())
        field.editingFinished.connect(timer.stop)
        field.editingFinished.connect(changed)


class DurationBox(QSpinBox):
    def __init__(self,upper=False):
        super().__init__()
        self.setRange(0,86400)
        self.setValue(self.maximum() if upper else 0)
        self.setSingleStep(5)
        self.setButtonSymbols(QSpinBox.NoButtons)
        self.setAlignment(ALIGN)
        self.setToolTip(tr("Введите 5 10 или 5:10 для 5 минут 10 секунд. ∞ — без ограничения."))

    def textFromValue(self,value):
        return "∞" if value==self.maximum() else duration_text(value)

    def valueFromText(self,text):
        if text=="∞":
            return self.maximum()
        minutes,sep,seconds = text.partition(":")
        return int(minutes)*60+int(seconds) if sep else int(minutes)

    def validate(self,text,pos):
        from PySide6.QtGui import QValidator
        text = text.replace(" ",":")
        if text=="∞" or (text.isdecimal() and len(text)<=5 and int(text)<=self.maximum()):
            return QValidator.Acceptable,text,pos
        minutes,sep,seconds = text.partition(":")
        if not text or (minutes.isdecimal() and sep and not seconds):
            return QValidator.Intermediate,text,pos
        if minutes.isdecimal() and len(minutes)<=4 and seconds.isdecimal() and len(seconds)<=2 and int(seconds)<60 and self.valueFromText(text)<=self.maximum():
            return QValidator.Acceptable,text,pos
        return QValidator.Invalid,text,pos


class FarmRanges(QFrame):
    def __init__(self,changed,reset):
        super().__init__()
        self.setObjectName("filters")
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(12,10,12,10)
        self.grid.setSpacing(9)
        self.groups = []
        self.fields = {}
        for title,key,limit in [("PP 99%","pp",5000),(tr("Звёзды"),"stars",30),
                                ("BPM","bpm",9999),(tr("Длина"),"sec",86400)]:
            group = QWidget()
            group.setObjectName("rangeGroup")
            layout = box(group,True,gap=5)
            layout.addWidget(label(title,"sub"))
            pair = []
            for upper in (False,True):
                if upper:
                    layout.addWidget(label("–","sub"))
                if key=="sec":
                    field = DurationBox(upper)
                else:
                    field = number(limit,limit if upper else 0,key=="stars",upper)
                field.setFixedWidth(72)
                field.setAccessibleName(title+(" max" if upper else " min"))
                layout.addWidget(field)
                pair.append(field)
            layout.addStretch()
            self.fields[key] = pair
            self.groups.append(group)
        live_filters(self,(field for pair in self.fields.values() for field in pair),changed)
        self.reset = button(tr("Сбросить"),reset,"link")
        self.columns = 0
        self.arrange(2)

    def arrange(self,columns):
        if columns==self.columns:
            return
        self.columns = columns
        for i,group in enumerate(self.groups):
            self.grid.addWidget(group,i//columns,i%columns)
        self.grid.addWidget(self.reset,0,columns,4//columns,1)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.arrange(4 if self.width()>=1040 else 2)

    def bounds(self):
        return {key:(lo.value(),hi.value()) for key,(lo,hi) in self.fields.items()}


class Songs(QAbstractTableModel):
    def __init__(self,owner,basket):
        super().__init__(owner)
        self.owner = owner
        self.basket = basket
        self.rows = []
        self.queue = False
        self.compact = False
        self.headers = ["","",tr("Карта / исполнитель"),tr("Сложность"),tr("Сыграно"),tr("В избранном"),tr("Публикация"),tr("Длина"),"","",""]

    def rowCount(self,parent=QModelIndex()):
        return 0 if parent.isValid() else len(self.rows)

    def columnCount(self,parent=QModelIndex()):
        return 4 if self.basket else 11

    def headerData(self,col,orientation,role):
        if orientation==Qt.Horizontal and not self.basket and self.owner.tab==3:
            if col in FARM_SORTS and role==Qt.ToolTipRole:
                return tr("Сортировать по PP") if col==3 else tr("Сортировать по числу проходов")
            if role==Qt.DisplayRole:
                order = self.owner.farm_order
                arrow = (" ↓" if order<0 else " ↑") if order and abs(order)==col else ""
                return ["","",tr("Карта"),"PP 99%",tr("Моды"),tr("Длина"),
                        tr("Звёзды"),"BPM",tr("Проходы"),"",""][col]+arrow
        title = self.headers[col] if orientation==Qt.Horizontal and col<len(self.headers) else ""
        if self.compact and not self.queue:
            title = {2:tr("Карта"),3:tr("Звёзды"),5:tr("Избранное"),6:tr("Дата")}.get(col,title)
        if not self.basket and col==3 and self.owner.tab in (0,1) and role==Qt.ToolTipRole:
            return "99% FC · NM · osu!stable"
        if orientation==Qt.Horizontal and not self.basket and not self.queue and col in HEADER_SORTS and self.owner.tab==0:
            descending, ascending = HEADER_SORTS[col]
            order = self.owner.sort.currentIndex()
            if role==Qt.ToolTipRole:
                next_order = ascending if order==descending else descending
                return tr(SORT_OPTIONS[next_order]) + (tr(" · Загруженные результаты") if col==3 else "")
            if role==Qt.DisplayRole and order in (descending,ascending):
                return title + (" ↓" if order==descending else " ↑")
        if orientation==Qt.Horizontal and role==Qt.DisplayRole:
            if not self.basket and self.owner.tab==4:
                return ["","",tr("Карта"),tr("Импорт"),tr("Сложностей"),"","","","","",""][col]
            if self.queue and col in (3,4):
                return tr("Состояние") if col==3 else tr("Действие")
            return title

    def assign(self,rows,queue=False):
        if queue!=self.queue or len(rows)!=len(self.rows):
            self.beginResetModel()
            self.rows = rows
            self.queue = queue
            self.endResetModel()
        else:
            self.rows = rows
            if rows:
                self.dataChanged.emit(self.index(0,0),self.index(len(rows)-1,self.columnCount()-1))

    def data(self,index,role=Qt.DisplayRole):
        if not index.isValid() or role not in (Qt.DisplayRole,Qt.ToolTipRole,Qt.AccessibleTextRole):
            return None
        m = self.rows[index.row()]
        key = m["id"]
        col = index.column()
        if col==self.columnCount()-1:
            return tr("Открыть на сайте osu!") if role!=Qt.DisplayRole else "↗"
        if col==9:
            if key in e.installed:
                return tr("Установлено") if role!=Qt.DisplayRole else "done"
            if key in self.owner.pending:
                return tr("В очереди") if role!=Qt.DisplayRole else "queued"
            return (tr("Скачать только эту сложность")+" · "+m["version"]+" · #"+str(m["bid"])) if role!=Qt.DisplayRole else "download"
        if self.basket and col==1 and role==Qt.ToolTipRole:
            names = [f"{d[1]:.2f} ★ · {d[5]} · #{d[4]}" for d in m["diffs"] if d[4] in m["chosen"]]
            return tr("Выбрать сложности")+"\n"+"\n".join(names)
        if self.basket and col==2:
            return tr("Убрать из подборки") if role!=Qt.DisplayRole else "×"
        if role==Qt.ToolTipRole:
            if m.get("farm"):
                return m["title"]+" · "+m["version"]+" · "+pp.mods_text(m["mods"])+"\n99% FC · osu-pps.com"
            if m.get("history"):
                return m["title"]+" · "+m["artist"]
            if self.queue:
                return tr(m.get("reason")) or m["title"]
            return f"{m['title']} · {m['artist']} · {m['author']}\n{m['version']} · #{m['bid']}\n{m['sec']//60}:{m['sec']%60:02} · {round(m['bpm'])} BPM · 99% FC NM"
        if self.basket:
            if col==1:
                total = "…" if m.get("partial") else str(len(m["diffs"]))
                if len(m["chosen"])==1:
                    diff = next((d for d in m["diffs"] if d[4] in m["chosen"]),None)
                    if diff:
                        mod = (" "+pp.mods_text(m["mods"]) if m.get("partial") and m.get("mods") else
                               " NM" if m.get("farm") else "")
                        return m["title"]+"\n"+f"{diff[1]:.2f} ★{mod} · {duration_text(diff[3])} ▼  {diff[5]}"
                return m["title"]+"\n"+duration_text(m["sec"])+"  ·  "+str(len(m["chosen"]))+"/"+total+" ▼  ·  "+m["artist"]
            return ""
        if m.get("history"):
            return {2:m["title"]+"\n"+m["artist"],3:m["time"],4:str(m["count"] or "—")}.get(col,"")
        if m.get("farm"):
            selected = self.owner.selection.get(key)
            checked = selected and m["bid"] in selected["chosen"]
            return {0:"☑" if checked else "☐" if self.owner.available(key) else "",
                    2:m["title"]+"\n"+m["artist"]+" · "+m["version"],
                    3:f"{m['pp']} pp",4:pp.mods_text(m["mods"]),5:duration_text(m["sec"]),
                    6:f"★ {m['stars']:.2f}"+("\n"+pp.mods_text(m["mods"]) if m["mods"] else ""),
                    7:str(m["bpm"]),8:fmt(m["passes"])}.get(col,"")
        if col==2:
            artist = m["artist"]
            if not self.queue:
                author = m["author"]
                if key in e.installed:
                    author = tr("Установлено")
                elif key in self.owner.pending:
                    author = tr("В очереди")
                artist += "  ·  "+author+"  ·  "+m["version"]
            return m["title"]+"\n"+artist
        if self.queue:
            state = m["state"]
            if col==3:
                status = {"wait":tr("Ожидает"),"active":tr("Загрузка"),"done":tr("Установлено"),"error":tr("Ошибка"),"sent":tr("Передано игре")}[state]
                size,total = e.progress.get(key,(0,0))
                return status+(f"  {size*100//total}%" if total else "")
            if col==4:
                return {"sent":tr("Передать ещё"),"active":""}.get(state,tr("Убрать"))
            return ""
        if col==0 and self.owner.available(key):
            return "☑" if self.owner.is_selected(m) else "☐"
        if col==3:
            value = self.owner.pp_values.get(m["bid"])
            points = f"{value} pp" if value is not None else "— pp"
            return f"★ {m['stars']:.2f} · {points}\n{round(m['bpm'])} bpm"
        if col in (4,5):
            n = m.get("plays" if col==4 else "favourites")
            return fmt(n) if n is not None else "—"
        if col==7:
            return duration_text(m["sec"])
        if col==6:
            status = {1:"Ranked",2:"Approved",3:"Qualified",4:"Loved",0:"Pending",-1:"WIP",-2:"Graveyard"}.get(m["status"],"")
            date = ".".join(reversed(m.get("submitted","").split("-"))) or "—"
            return date+"\n"+status
        return ""


class SongDelegate(QStyledItemDelegate):
    def artwork(self,painter,cell,window,key):
        bounds = QRectF(0,0,cell.width()-12,50)
        bounds.moveCenter(QRectF(cell).center())
        mask = QPainterPath()
        mask.addRoundedRect(bounds,7,7)
        painter.setClipPath(mask)
        pix = window.cover(key)
        painter.fillRect(bounds,QColor("#30303b"))
        if pix and not pix.isNull():
            painter.setRenderHint(QPainter.SmoothPixmapTransform)
            scale = min(pix.width()/bounds.width(),pix.height()/bounds.height())
            crop = QRectF(0,0,bounds.width()*scale,bounds.height()*scale)
            crop.moveCenter(QRectF(pix.rect()).center())
            painter.drawPixmap(bounds,pix,crop)
    def details(self,painter,rect,item):
        painter.save()
        painter.setClipping(False)
        font = QFont("Inter")
        font.setPixelSize(13)
        painter.setFont(font)
        painter.setPen(QColor("#c4c0ce"))
        chosen = self.parent().model().owner.selection.get(item["id"],{}).get("chosen",())
        for i,(mode,stars,bpm,sec,bid,name) in enumerate(sorted(item["diffs"],key=lambda d:d[1],reverse=True)):
            painter.setPen(QColor("#f3b1bb" if bid in chosen else "#c4c0ce"))
            painter.drawText(10,rect.top()+96+i*26,"☑" if bid in chosen else "☐")
            ar,od,cs,combo = item.get("details",{}).get(bid,("—",)*4)
            fields = f"{stars:.2f} ★    AR {ar}    OD {od}    CS {cs}    {sec//60}:{sec%60:02}    {combo}×"
            title = painter.fontMetrics().elidedText(name,Qt.ElideRight,rect.width()-10)
            painter.drawText(rect.left()+6,rect.top()+96+i*26,title)
            painter.drawText(rect.right()+15,rect.top()+96+i*26,fields)
        painter.restore()

    def paint(self,painter,option,index):
        view = self.parent()
        model = index.model()
        col = index.column()
        key = model.rows[index.row()]["id"]
        selected = not model.queue and not model.basket and key in model.owner.selection
        if selected and "bid" in model.rows[index.row()]:
            selected = model.owner.is_selected(model.rows[index.row()])
        hover = view.hovered==index.row()
        base = "#1e1e25" if model.basket else "#141419"
        if selected:
            base = "#352730"
        rect = option.rect
        expanded = not model.basket and model.owner.tab==0 and key in model.owner.expanded
        painter.save()
        painter.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
        painter.setClipRect(rect)
        painter.fillRect(rect,QColor(base))
        if hover:
            painter.fillRect(rect,QColor(255,235,246,int(29*view.intensity)))
        painter.setPen(QColor("#2c2c34"))
        painter.drawLine(rect.bottomLeft(),rect.bottomRight())
        if expanded:
            rect = rect.adjusted(0,0,0,78-rect.height())
        text = index.data()
        cover = 0 if model.basket else 1
        if col==cover:
            self.artwork(painter,rect,model.owner,key)
        elif col==cover+1:
            title,_,artist = text.partition("\n")
            for value,size,weight,color,offset in [
                    (title,16,650,"#faf9fc",-25),(artist,14,500,"#bbb9c6",1)]:
                font = QFont("Inter")
                font.setHintingPreference(QFont.PreferFullHinting)
                font.setPixelSize(size)
                font.setWeight(QFont.Weight(weight))
                painter.setFont(font)
                painter.setPen(QColor(color))
                line = rect.adjusted(6,0,-6,0)
                line.setTop(rect.center().y()+offset)
                line.setHeight(24)
                short = painter.fontMetrics().elidedText(value,Qt.ElideRight,line.width())
                painter.drawText(line,Qt.AlignVCenter,short)
        elif col==9:
            painter.translate(rect.center())
            painter.setPen(Qt.NoPen)
            if hover and text=="download":
                painter.setBrush(QColor("#573d4a"))
                painter.drawRoundedRect(QRectF(-14,-14,28,28),8,8)
            painter.setPen(QPen(QColor("#f3b1bb" if text=="download" else "#918c9c"),
                                1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
            if text=="download":
                painter.drawLine(0,-7,0,3)
                painter.drawLine(-4,-1,0,3)
                painter.drawLine(4,-1,0,3)
                painter.drawLine(-6,6,6,6)
            elif text=="done":
                painter.drawLine(-6,0,-2,4)
                painter.drawLine(-2,4,6,-5)
            else:
                painter.drawEllipse(QRectF(-6,-6,12,12))
                painter.drawLine(0,-3,0,0)
                painter.drawLine(0,0,3,2)
        elif col==model.columnCount()-1 or (model.basket and col==2):
            painter.translate(rect.center())
            painter.setPen(Qt.NoPen)
            if hover:
                painter.setBrush(QColor("#504653"))
                painter.drawRoundedRect(QRectF(-14,-14,28,28),8,8)
            painter.setPen(QPen(QColor("#fff0f5" if hover else "#aaa8b8"),1.6,Qt.SolidLine,Qt.RoundCap))
            if model.basket and col==2:
                painter.drawLine(-5,-5,5,5)
                painter.drawLine(-5,5,5,-5)
            else:
                painter.drawLine(-5,5,5,-5)
                painter.drawLine(-4,-5,5,-5)
                painter.drawLine(5,-5,5,4)
        elif col==0:
            if text:
                painter.translate(rect.center())
                painter.setBrush(QColor("#f3b1bb") if selected else Qt.NoBrush)
                painter.setPen(QPen(QColor("#f3b1bb" if selected else "#898895"),1.3))
                painter.drawRoundedRect(QRectF(-8,-8,16,16),4,4)
                if selected:
                    painter.setPen(QPen(QColor("#341821"),2,Qt.SolidLine,Qt.RoundCap))
                    painter.drawLine(-4,0,-1,3)
                    painter.drawLine(-1,3,5,-4)
        else:
            primary,_,secondary = text.partition("\n")
            if col==3 and model.owner.tab==0:
                secondary += "  ▲" if expanded else "  ▼"
            font = QFont("Inter")
            font.setPixelSize(15)
            font.setHintingPreference(QFont.PreferFullHinting)
            font.setWeight(QFont.Weight(650) if col==3 else QFont.Medium)
            painter.setFont(font)
            painter.setPen(QColor("#f3b1bb" if col==3 else "#e2dfe8"))
            painter.drawText(rect.translated(0,-11 if secondary else 0),ALIGN,primary)
            if secondary:
                font.setPixelSize(14)
                font.setWeight(QFont.Medium)
                painter.setFont(font)
                painter.setPen(QColor("#b9b8c5"))
                painter.drawText(rect.translated(0,11),ALIGN,secondary)
        painter.restore()


class SongList(QTableView):
    def __init__(self,owner,basket=False):
        super().__init__()
        self.hovered = -1
        self.intensity = 0.
        self.highlight = QVariantAnimation(self)
        self.highlight.setDuration(110)
        self.highlight.setStartValue(0.)
        self.highlight.setEndValue(1.)
        self.highlight.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.highlight.valueChanged.connect(self.light)
        self.setModel(Songs(owner,basket))
        self.setItemDelegate(SongDelegate(self))
        self.setMouseTracking(True)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.viewport().setCursor(Qt.PointingHandCursor)
        bar = self.verticalScrollBar()
        bar.valueChanged.connect(self.track)
        self.motion = QPropertyAnimation(bar,b"value",self)
        self.motion.setDuration(165)
        self.motion.setEasingCurve(QEasingCurve.Type.OutCubic)
        bar.sliderPressed.connect(self.motion.stop)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.resize_columns()

    def mouseReleaseEvent(self,event):
        # The detail lines share one Qt row. Route clicks by their vertical offset.
        self.detail_line = None
        point = event.position().toPoint()
        row = self.rowAt(point.y())
        if row>=0 and not self.model().basket and self.model().owner.tab==0:
            offset = point.y()-self.rowViewportPosition(row)-78
            if offset>=0:
                self.detail_line = offset//26
        try:
            super().mouseReleaseEvent(event)
        finally:
            self.detail_line = None

    def paintEvent(self,event):
        super().paintEvent(event)
        model = self.model()
        if not model.basket and not model.rows and model.owner.tab in (0,3):
            painter = QPainter(self.viewport())
            painter.setPen(QColor("#bdb9c8"))
            painter.drawText(self.viewport().rect(),ALIGN,model.owner.empty_text())
            painter.end()
            return
        if model.basket or model.owner.tab!=0 or not model.owner.expanded:
            return
        painter = QPainter(self.viewport())
        first = max(0,self.rowAt(0))
        for i in range(first,len(model.rows)):
            if self.rowViewportPosition(i)>=self.viewport().height():
                break
            if model.rows[i]["id"] in model.owner.expanded:
                rect = self.visualRect(model.index(i,2))
                self.itemDelegate().details(painter,rect,model.rows[i])
        painter.end()

    def resize_columns(self):
        model = self.model()
        if not model or model.basket:
            return
        compact = self.width()<860
        model.compact = compact
        self.horizontalHeader().setMinimumSectionSize(32)
        widths = ([32,58,0,122,78,87,90,54,0,32,32] if compact else
                  [38,88,0,151,100,124,120,76,0,38,38])
        if model.owner.tab==3:
            widths = ([32,60,0,85,62,60,69,55,82,32,32] if compact else
                      [38,88,0,104,86,80,87,76,112,38,38])
        if model.queue or model.owner.tab==4:
            widths[3:5] = [180,125]
        for i,width in enumerate(widths):
            if width and not self.isColumnHidden(i) and self.columnWidth(i)!=width:
                self.setColumnWidth(i,width)
        model.headerDataChanged.emit(Qt.Horizontal,3,6)

    def light(self,value):
        self.intensity = value
        if self.hovered>=0:
            self.viewport().update(0,self.rowViewportPosition(self.hovered),
                                   self.viewport().width(),self.rowHeight(self.hovered))

    def track(self):
        pos = self.viewport().mapFromGlobal(self.cursor().pos())
        row = self.rowAt(pos.y()) if self.viewport().rect().contains(pos) else -1
        if row!=self.hovered:
            self.hovered = row
            self.highlight.stop()
            if row>=0:
                self.highlight.start()
            self.viewport().update()

    def viewportEvent(self,event):
        if event.type()==QEvent.MouseMove:
            self.track()
        elif event.type()==QEvent.Leave:
            self.hovered = -1
            self.viewport().update()
        return super().viewportEvent(event)

    def wheelEvent(self,event):
        if event.pixelDelta().y() or not event.angleDelta().y():
            self.motion.stop()
            super().wheelEvent(event)
            return
        bar = self.verticalScrollBar()
        start = self.motion.endValue() if self.motion.state()==QPropertyAnimation.Running else bar.value()
        end = start-round(event.angleDelta().y()*1.25)
        self.motion.stop()
        self.motion.setStartValue(bar.value())
        self.motion.setEndValue(max(0,min(end,bar.maximum())))
        self.motion.start()
        event.accept()

    def display(self,rows,queue=False):
        bar = self.verticalScrollBar()
        position = bar.value()
        self.model().assign(rows,queue)
        self.doItemsLayout()
        bar.setValue(position)
        self.track()


class Window(QMainWindow):
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,"bottom"):
            compact = self.width()<1230
            self.bottom.setFixedWidth(310 if compact else 382)
            margin = 12 if compact else 20
            self.bottom.layout().setContentsMargins(margin,20,margin,20)
            self.basket.setColumnWidth(0,60 if compact else 80)

    def __init__(self):
        super().__init__()
        self.setWindowTitle("osumap")
        self.resize(1390,880)
        self.setMinimumSize(1080,720)
        self.settings = QSettings("osumap","Desktop")
        self.events = SimpleQueue()
        self.network = QNetworkAccessManager(self)
        self.covers = {}
        self.loading = set()
        self.tab = self.offset = self.batch_start = 0
        self.scroll_positions = [0]*5
        self.expanded = set()
        self.show_sidebar = False
        self.farm = None
        self.farm_rows = []
        self.farm_order = 0
        self.farm_loading = False
        self.farm_timeout = QTimer(self)
        self.farm_timeout.setSingleShot(True)
        self.farm_timeout.timeout.connect(lambda:self.farm_ready(None,"timeout"))
        self.farm_generation = 0
        self.history = []
        self.pp_values = {}
        self.pp_pending = set()
        self.details_loading = set()
        self.goal = SEARCH_BATCH
        self.failed = False
        self.fetch_timer = QTimer(self)
        self.fetch_timer.setSingleShot(True)
        self.fetch_timer.timeout.connect(self.ensure_results)
        self.search_timeout = QTimer(self)
        self.search_timeout.setSingleShot(True)
        self.search_timeout.timeout.connect(self.search_timed_out)
        self.busy = self.scanning = self.exhausted = False
        self.catalog = {}
        self.preview = None
        self.preview_timer = QTimer(self)
        self.preview_timer.setSingleShot(True)
        self.preview_timer.timeout.connect(self.preview_local)
        self.selection = {}
        self.filtered = []
        self.jobs = []
        self.pending = set()
        self.query = ""
        self.popular = False
        self.catalog_sort = None
        self.catalog_index = 0
        self.sayobot_cursor = 0
        self.catalog_error = ""
        self.catalog_filters = None
        self.generation = 0
        self.send_after_fill = False
        self.target = None
        self.root = None
        self.watcher = QFileSystemWatcher()
        self.watcher.directoryChanged.connect(self.schedule_scan)
        self.debounce = QTimer(self)
        self.debounce.setSingleShot(True)
        self.debounce.timeout.connect(self.scan)
        central = QWidget()
        self.setCentralWidget(central)
        self.body = box(central,gap=0)
        self.sidebar()
        self.content()
        self.restore_preferences()
        self.sort.currentIndexChanged.connect(self.change_sort)
        self.method.currentIndexChanged.connect(self.save_preferences)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.timer.start(150)
        self.last = 0
        self.last_scan = time.monotonic()
        self.refresh_jobs()
        self.switch(0)
        override = self.settings.value("game","")
        self.root = Path(override) if override and Path(override,"osu!.exe").is_file() else e.detect()
        self.scan()
        self.start_search()
        self.update_timer = QTimer(self)
        self.update_timer.timeout.connect(self.check_release)
        self.update_timer.start(6*60*60*1000)
        QTimer.singleShot(1500,self.check_release)

    def sidebar(self):
        header = QFrame()
        header.setObjectName("top")
        self.body.addWidget(header)
        nav = box(header, True, gap=18)
        nav.setContentsMargins(26,0,26,0)
        profile = "https://github.com/lyamin0"
        brand = button("osumap",lambda:QDesktopServices.openUrl(QUrl(profile)),"brand")
        brand.setIcon(QApplication.windowIcon())
        brand.setIconSize(QSize(30,30))
        brand.setToolTip(profile)
        nav.addWidget(brand)
        nav.addSpacing(6)
        self.nav = {}
        for i,text in [(0,tr("Подборка")),(3,tr("Фарм")),(2,tr("Очередь")),(4,tr("История"))]:
            b = button(text,lambda i=i:self.switch(i),"nav")
            b.setCheckable(True)
            nav.addWidget(b)
            self.nav[i] = b
        nav.addStretch()
        self.progress = None
        self.update_error = ""
        self.release = None
        self.checking = False
        self.update_button = button(tr("Обновления"),self.update_clicked,"link")
        self.update_button.setToolTip("osumap v"+VERSION)
        nav.addWidget(self.update_button)
        repo = profile+"/osu-render"
        renderer = button("osurender  ↗",lambda:QDesktopServices.openUrl(QUrl(repo)),"link")
        renderer.setToolTip(repo)
        nav.addWidget(renderer)
        self.language = button("RU" if language.ENGLISH else "EN", self.change_language,"link")
        nav.addWidget(self.language)
        self.dismissed_tag = None
        self.notice = QFrame()
        notice_row = box(self.notice,True,gap=8)
        notice_row.addStretch()
        self.notice_text = label("","active")
        notice_row.addWidget(self.notice_text)
        self.install_button = button("",self.update_clicked,"link")
        self.dismiss_button = button("×",self.dismiss_release,"link")
        notice_row.addWidget(self.install_button)
        notice_row.addWidget(self.dismiss_button)
        self.body.addWidget(self.notice)
        self.notice.hide()
        self.collection_banner = label("","active")
        self.collection_banner.setAlignment(Qt.AlignCenter)
        self.collection_banner.setMargin(6)
        self.body.addWidget(self.collection_banner)
        self.collection_banner.hide()

    def dismiss_release(self):
        self.dismissed_tag = self.release.tag
        self.notice.hide()

    def update_clicked(self):
        if self.checking or self.progress is not None:
            return
        if not self.release:
            self.check_release(True)
            return
        self.dismissed_tag = None
        self.update_error = ""
        self.update_progress(0)
        def report(percent):
            self.events.put((self.update_progress,percent,None))
        def ready(folder,error):
            if folder:
                try:
                    updater.launch(folder,self.release,language.ENGLISH)
                except OSError as exc:
                    updater.cleanup(folder)
                    error = str(exc)
                else:
                    self.close()
                    return
            self.update_error = error or "Update failed"
            self.update_progress(None)
        self.background(lambda:updater.download(self.release,e.DATA,report),ready)

    def update_progress(self,percent,error=None):
        self.progress = percent
        self.show_release()

    def check_release(self,manual=False):
        if self.checking or self.progress is not None:
            return
        self.checking = True
        self.show_release()
        if manual:
            self.update_button.setText(tr("Проверяю…"))
        def done(result,error):
            self.checking = False
            if error is None:
                if result != self.release:
                    self.update_error = ""
                self.release = result
            self.show_release()
            if manual and not self.release:
                self.update_button.setText(tr("Ошибка сети") if error else tr("Версия актуальна"))
                QTimer.singleShot(3500,self.show_release)
        self.background(lambda:updater.latest(VERSION),done)

    def show_release(self):
        busy = self.progress is not None
        self.update_button.setEnabled(not self.checking and not busy)
        self.install_button.setEnabled(not self.checking)
        self.install_button.setVisible(not busy)
        self.dismiss_button.setVisible(not busy)
        if self.release:
            action = "Update" if language.ENGLISH else "Обновить"
            self.update_button.setText(action+" "+self.release.tag)
            self.update_button.setToolTip(tr("Установить обновление и перезапустить osumap"))
            self.install_button.setText(tr("Повторить") if self.update_error else action)
            message = tr("Доступна новая версия osumap")+" "+self.release.tag
            if busy:
                message = tr("Скачивание обновления")+"  "+str(self.progress)+"%" if self.progress < 100 else tr("Проверка и перезапуск…")
            elif self.update_error:
                message = tr("Не удалось обновить osumap.")
            self.notice_text.setText(message)
            self.notice_text.setToolTip(self.update_error)
            self.notice.setVisible(self.dismissed_tag!=self.release.tag)
        else:
            self.notice.hide()
            self.update_button.setText(tr("Обновления"))
            self.update_button.setToolTip("osumap v"+VERSION)

    def change_language(self):
        language.ENGLISH = not language.ENGLISH
        self.settings.setValue("language","en" if language.ENGLISH else "ru")
        self.settings.sync()
        self.language.setText("RU" if language.ENGLISH else "EN")
        for widget in self.findChildren(QWidget):
            if isinstance(widget,(QPushButton,QCheckBox,QLabel)):
                widget.setText(language.swap(widget.text()))
            if isinstance(widget,QLineEdit):
                widget.setPlaceholderText(language.swap(widget.placeholderText()))
            if isinstance(widget,QComboBox):
                for i in range(widget.count()):
                    widget.setItemText(i,language.swap(widget.itemText(i)))
            if isinstance(widget,QSpinBox):
                widget.setSpecialValueText(language.swap(widget.specialValueText()))
            widget.setToolTip(language.swap(widget.toolTip()))
        self.show_release()
        self.farm_label.setText(tr("Фарм"))
        self.table.model().headers = [language.swap(t) for t in self.table.model().headers]
        self.title.setText([tr("Результаты"),tr("Выбранные"),tr("Очередь"),tr("Фарм"),tr("История")][self.tab])
        self.refresh_jobs()
        self.filter_farm()
        self.render()

    def filter_panel(self, parent):
        self.summary = label("","active")
        self.summary.setWordWrap(True)
        parent.addWidget(self.summary)
        self.panel = QFrame()
        self.panel.setObjectName("filters")
        parent.addWidget(self.panel)
        layout = box(self.panel,margins=12,gap=8)
        self.panel.hide()
        self.mode = combo(["osu! standard","taiko","catch","mania",tr("Все режимы")])
        self.statuses = {k:QCheckBox(name) for k,name in [
            (1,"Ranked"),(4,"Loved"),(3,"Qualified"),(0,"Pending"),
            (2,"Approved"),(-1,"WIP"),(-2,"Graveyard")]}
        self.duration = (DurationBox(),DurationBox(True))
        self.stars = (number(30,0,True),number(30,30,True,upper=True))
        self.bpm = (number(9999),number(9999,9999,upper=True))
        self.hide_owned = QCheckBox(tr("Скрыть установленные"))
        self.hide_owned.setChecked(True)
        self.min_plays = number(999999999)
        self.min_days = number(9999)
        self.min_plays.setSpecialValueText(tr("Любое"))
        self.min_days.setSpecialValueText(tr("Любой"))
        self.filters = [self.mode,*self.duration,*self.stars,*self.bpm,*self.statuses.values(),
                        self.min_plays,self.min_days,self.hide_owned]
        row(layout,self.mode,self.hide_owned,None)
        self.mode.currentIndexChanged.connect(self.change_filters)
        for check in [*self.statuses.values(),self.hide_owned]:
            check.toggled.connect(self.change_filters)
        row(layout,label(tr("Статус"),"sub"),*self.statuses.values(),None)
        ranges = box(None,True,gap=14)
        layout.addLayout(ranges)
        for title,fields,limit in [(tr("Сложность ★"),self.stars,15),("BPM",self.bpm,400),(tr("Длина"),self.duration,600)]:
            column = box(None,gap=3)
            ranges.addLayout(column,1)
            if fields!=self.duration:
                fields[1].setToolTip(tr("∞ — без ограничения"))
            row(column,label(title,"sub"),fields[0],label("–","sub"),fields[1],None).setSpacing(5)
            slider = RangeSlider(fields,limit,self.change_filters)
            self.filters.append(slider)
            column.addWidget(slider)
            for field in fields:
                field.setFixedWidth(64)
        self.min_plays.setFixedWidth(105)
        self.min_days.setFixedWidth(76)
        row(layout,label(tr("Игр от"),"sub"),self.min_plays,label(tr("Дней от"),"sub"),self.min_days,None)
        live_filters(self.panel,(*self.duration,*self.stars,*self.bpm,self.min_plays,self.min_days),self.change_filters)
        self.reset = button(tr("Сбросить"),self.reset_filters,"link")
        self.method = combo([tr("Случайный добор"),tr("Добор по порядку")])
        self.top_method = label(tr("Добор по числу игр"),"sub")
        self.rescan = button(tr("Обновить"),self.scan)
        self.locate = button(tr("Папка osu!…"),self.choose)
        self.video = QCheckBox(tr("С видео"))
        self.video.setChecked(self.settings.value("video",False,type=bool))
        self.video.toggled.connect(lambda on:self.settings.setValue("video",on))
        self.collections = QCheckBox(tr("Коллекции"))
        self.collections.setChecked(self.settings.value("collections",True,type=bool))
        self.collections.toggled.connect(lambda on:self.settings.setValue("collections",on))
        self.collections.setToolTip(tr("Автоматически добавлять в коллекции после закрытия osu!"))
        row(layout,self.method,self.top_method,self.locate,self.rescan,self.video,self.collections,None,self.reset)
        self.update_summary()

    def update_summary(self):
        active = [self.mode.currentText()] if self.mode.currentIndex()!=4 else []
        names = [w.text() for w in self.statuses.values() if w.isChecked()]
        if names:
            active.append(" + ".join(names))
        for fields,unit in [(self.stars,"★"),(self.bpm,"BPM"),(self.duration,tr("Длина"))]:
            low,high = fields
            if low.value() or high.value()!=high.maximum():
                end = high.text() if high.value()!=high.maximum() else "∞"
                span = f"{low.text()}–{end}"
                active.append(f"{unit} {span}" if fields==self.duration else f"{span} {unit}")
        if self.min_plays.value():
            active.append(f"≥ {fmt(self.min_plays.value())} "+tr("игр"))
        if self.min_days.value():
            active.append("≥ "+self.min_days.text()+" "+tr("дн."))
        if self.hide_owned.isChecked():
            active.append(tr("Установленные скрыты"))
        self.summary.setText("   ·   ".join(active))
        self.summary.setVisible(bool(active) and self.tab==0)
        self.filter_button.setText(tr("Фильтры") + (f"  {len(active)}" if active else ""))

    def content(self):
        outer = box(None,True,margins=23,gap=23)
        self.body.addLayout(outer,1)
        panel = QWidget()
        outer.addWidget(panel,1)
        layout = box(panel,gap=9)
        self.title = label(tr("Результаты"),"title")
        self.hint = label("","sub")
        self.open = button(tr("Открыть загрузки"),lambda:os.startfile(e.OUTPUT))
        self.searchbar = QWidget()
        top = box(self.searchbar,True)
        self.input = QLineEdit()
        self.input.setPlaceholderText(tr("Название, исполнитель или маппер"))
        self.input.returnPressed.connect(self.start_search)
        self.find = button(tr("Найти"),self.start_search)
        self.sort = combo([tr(name) for name in SORT_OPTIONS])
        self.sort.setMinimumWidth(192)
        top.addWidget(self.input,1)
        top.addWidget(self.find)
        self.presets = combo([tr("Пресеты"),tr("Стримы"),tr("Джампы"),tr("Фарм PP"),tr("Тренировка аима"),tr("Разминка")])
        self.presets.activated.connect(self.apply_preset)
        self.presets.setMinimumWidth(166)
        self.input.textEdited.connect(lambda: self.presets.setCurrentIndex(0))
        top.addWidget(self.presets)
        self.filter_button = button(tr("Фильтры"),lambda:self.panel.setVisible(self.panel.isHidden()))
        top.addWidget(self.filter_button)
        layout.addWidget(self.searchbar)
        self.filter_panel(layout)
        self.quantity = button(tr("Количество"),self.open_quantity)
        row(layout,self.title,self.hint,None,self.quantity,self.sort,self.open)
        self.farm_bar = QWidget()
        self.farm_bar.setToolTip("osu!standard · osu-pps.com · 99% FC")
        farm = box(self.farm_bar,True)
        self.farm_label = label(tr("Фарм"),"title")
        farm.addWidget(self.farm_label)
        self.farm_query = QLineEdit()
        self.farm_query.setPlaceholderText(tr("Название, исполнитель, сложность"))
        self.farm_query.textChanged.connect(self.filter_farm)
        farm.addWidget(self.farm_query,1)
        self.mod_buttons = {}
        for name,bit in pp.MODS.items():
            check = QCheckBox(name)
            self.mod_buttons[bit] = check
            check.toggled.connect(self.filter_farm)
            farm.addWidget(check)
        self.farm_hide_owned = QCheckBox(tr("Скрыть установленные"))
        default_hide = self.settings.value("search/hideOwned",True,type=bool)
        self.farm_hide_owned.setChecked(self.settings.value("farm/hideOwned",default_hide,type=bool))
        self.farm_hide_owned.toggled.connect(lambda on:self.settings.setValue("farm/hideOwned",on))
        self.farm_hide_owned.toggled.connect(self.filter_farm)
        farm.addWidget(self.farm_hide_owned)
        self.farm_toggle = button(tr("Фильтры"),self.toggle_farm_ranges)
        farm.addWidget(self.farm_toggle)
        layout.addWidget(self.farm_bar)
        self.farm_ranges = FarmRanges(self.filter_farm,self.reset_farm)
        layout.addWidget(self.farm_ranges)
        self.farm_ranges.hide()
        self.farm_summary = label("","active")
        self.farm_summary.setWordWrap(True)
        layout.addWidget(self.farm_summary)
        self.actions = QWidget()
        actions = box(self.actions,True)
        self.pause = button(tr("Пауза"),lambda:self.command("resume" if e.paused.is_set() else "pause"))
        self.cancel = button(tr("Отменить всё"),lambda:self.command("cancel"),"link")
        for b in [self.pause,self.cancel,button(tr("Повторить ошибки"),lambda:self.command("retry")),
                  button(tr("Скрыть готовые"),lambda:self.command("clear"))]:
            actions.addWidget(b)
        actions.addStretch()
        layout.addWidget(self.actions)
        self.transfer = label("","sub")
        layout.addWidget(self.transfer)
        self.connection_hint = label("","active")
        self.connection_hint.setWordWrap(True)
        self.connection_hint.hide()
        layout.addWidget(self.connection_hint)
        self.table = SongList(self)
        self.table.verticalScrollBar().valueChanged.connect(self.scrolled)
        self.table.verticalScrollBar().valueChanged.connect(self.request_pp)
        self.opacity = QGraphicsOpacityEffect(self.table)
        self.opacity.setOpacity(1.)
        self.opacity.setEnabled(False)
        self.table.setGraphicsEffect(self.opacity)
        self.transition = QPropertyAnimation(self.opacity,b"opacity",self)
        self.transition.setDuration(135)
        self.transition.finished.connect(lambda:self.opacity.setEnabled(False))
        self.transition.setStartValue(.45)
        self.transition.setEndValue(1.)
        self.transition.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(78)
        self.table.setShowGrid(False)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.table.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.table.setIconSize(QSize(76,46))
        self.table.setWordWrap(False)
        self.table.clicked.connect(lambda ix:self.click(ix.row(),ix.column()))
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch)
        header.setSectionsClickable(True)
        header.setMouseTracking(True)
        header.sectionEntered.connect(self.header_hover)
        header.sectionClicked.connect(self.header_clicked)
        layout.addWidget(self.table,1)
        self.all = button(tr("Выбрать загруженные"),self.select_loaded)
        self.retry_search = button(tr("Повторить поиск"),self.retry_loading)
        self.retry_search.hide()
        self.message = label("","sub")
        self.message.setWordWrap(True)
        self.more = button(tr("Загрузить ещё"),self.load_more)
        row(layout,self.all,self.message,None,self.retry_search,self.more)
        self.bottom = QFrame()
        self.bottom.setObjectName("basket")
        self.bottom.setFixedWidth(382)
        outer.addWidget(self.bottom)
        tools = box(self.bottom,margins=20,gap=12)
        self.clear = button(tr("Очистить"),self.clear_selection,"link")
        self.basket_title = label(tr("Выбранные"),"title")
        self.close_panel = button("×",self.hide_sidebar,"link")
        row(tools,self.basket_title,None,self.clear,self.close_panel)
        self.basket = SongList(self,True)
        self.basket.setObjectName("chosen")
        self.basket.setColumnWidth(3,36)
        self.basket.horizontalHeader().hide()
        self.basket.verticalHeader().hide()
        self.basket.verticalHeader().setDefaultSectionSize(72)
        self.basket.setColumnWidth(0,80)
        self.basket.setColumnWidth(2,34)
        self.basket.setIconSize(QSize(72,46))
        self.basket.horizontalHeader().setSectionResizeMode(1,QHeaderView.ResizeMode.Stretch)
        self.basket.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.basket.setSelectionMode(QAbstractItemView.SelectionMode.NoSelection)
        self.basket.setShowGrid(False)
        self.basket.clicked.connect(lambda ix:self.basket_click(ix.row(),ix.column()))
        self.basket_keys = []
        self.empty = label(tr("Отметьте карты в списке слева\nили введите количество ниже."),"sub")
        self.empty.setAlignment(ALIGN)
        tools.addWidget(self.empty,1)
        tools.addWidget(self.basket,1)
        rule = QFrame()
        rule.setObjectName("rule")
        rule.setFixedHeight(1)
        tools.addWidget(rule)
        tools.addWidget(label(tr("Количество"),"section"))
        self.count = number(100000)
        self.count.setObjectName("quantity")
        self.count.setAlignment(Qt.AlignmentFlag.AlignLeft)
        self.count.setAccessibleName(tr("Количество наборов"))
        self.count.valueChanged.connect(self.update_buttons)
        tools.addWidget(self.count)
        self.explain = label("","sub")
        self.explain.setWordWrap(True)
        tools.addWidget(self.explain)
        self.fill = button(tr("Подобрать"),self.autofill)
        self.send = button(tr("Скачать и импортировать"),self.enqueue,"primary")
        tools.addWidget(self.fill)
        tools.addWidget(self.send)

    def basket_click(self,i,col):
        if col in (0,1) and not self.target:
            self.choose_difficulties(i)
        elif col==2 and not self.target:
            self.selection.pop(self.basket_keys[i],None)
            self.count.setValue(len(self.selection))
            self.selection_changed()
        elif col==3:
            self.open_site(self.basket_keys[i])

    def open_quantity(self):
        self.show_sidebar = True
        self.update_buttons()
        self.count.setFocus()
        self.count.selectAll()

    def hide_sidebar(self):
        self.show_sidebar = False
        self.count.setValue(0)
        self.update_buttons()

    def apply_preset(self,index):
        if not index:
            return
        if index==3:
            self.presets.setCurrentIndex(0)
            self.switch(3)
            return
        self.input.setText({1:"stream",2:"jump",4:"aim",5:""}[index])
        low,high,bpm,length = {1:(5,7,170,0),2:(5,7,140,1),4:(4.5,6.5,130,0),5:(3,4.5,0,1)}[index]
        for field in self.filters:
            field.blockSignals(True)
        self.mode.setCurrentIndex(0)
        self.duration[0].setValue(0)
        self.duration[1].setValue(120 if length else self.duration[1].maximum())
        self.stars[0].setValue(low)
        self.stars[1].setValue(high)
        self.bpm[0].setValue(bpm)
        self.bpm[1].setValue(self.bpm[1].maximum())
        self.min_plays.setValue(0)
        self.min_days.setValue(0)
        for key,check in self.statuses.items():
            check.setChecked(key==1)
        for field in self.filters:
            field.blockSignals(False)
        self.save_preferences()
        self.start_search()

    def choose_difficulties(self,i):
        item = self.selection[self.basket_keys[i]]
        if item.get("partial") and item["id"] in self.details_loading:
            self.message.setText(tr("Загружаю сложности…"))
            return
        menu = QMenu(self)
        menu.setStyleSheet("QMenu {background:#23222b;border:1px solid #44434b;padding:8px} QCheckBox {padding:6px}")
        for mode,stars,bpm,sec,bid,name in sorted(item["diffs"],key=lambda d:d[1],reverse=True):
            check = QCheckBox(f"{stars:.2f} ★   {duration_text(sec)}   {name}   ·   {['osu!','taiko','catch','mania'][mode]}")
            check.setChecked(bid in item["chosen"])
            check.toggled.connect(lambda on,bid=bid:self.toggle_difficulty(item,bid,on,item.get("from_farm",False)))
            action = QWidgetAction(menu)
            action.setDefaultWidget(check)
            menu.addAction(action)
        menu.addSeparator()
        def select_all():
            for diff in item["diffs"]:
                if diff[4] not in item["chosen"]:
                    self.toggle_difficulty(item,diff[4],True,item.get("from_farm",False))
        menu.addAction(tr("Выбрать все"),select_all)
        rect = self.basket.visualRect(self.basket.model().index(i,1))
        menu.exec(self.basket.viewport().mapToGlobal(rect.bottomLeft()))
        if not item["chosen"]:
            self.selection.pop(item["id"],None)
            self.count.setValue(len(self.selection))
        self.basket.viewport().update()
        self.render()

    def toggle_difficulty(self,item,bid,on,farm=False):
        if on:
            item["chosen"].add(bid)
            if farm:
                item.setdefault("farm_ids",set()).add(bid)
        else:
            item["chosen"].discard(bid)
            item.get("farm_ids",set()).discard(bid)
        self.basket.viewport().update()

    def open_site(self,key):
        QDesktopServices.openUrl(QUrl(f"https://osu.ppy.sh/beatmapsets/{key}"))

    def draw_basket(self):
        keys = list(self.selection)
        if keys!=self.basket_keys or any(self.selection[k] is not row for k,row in zip(keys,self.basket.model().rows)):
            self.basket_keys = keys
            self.basket.display(list(self.selection.values()))

    def background(self, task, done):
        def run():
            try:
                self.events.put((done,task(),None))
            except Exception as exc:
                self.events.put((done,None,str(exc)))
        threading.Thread(target=run,daemon=True).start()

    def poll(self):
        while not self.events.empty():
            done,data,error = self.events.get()
            done(data,error)
        if time.monotonic()-self.last > 1:
            self.refresh_jobs()
            self.last = time.monotonic()

    def schedule_scan(self):
        self.debounce.start(900)

    def choose(self):
        path = QFileDialog.getExistingDirectory(self,tr("Папка osu!stable"),str(self.root or Path.home()))
        if path:
            self.root = Path(path)
            self.scan()

    def scan(self):
        if self.scanning:
            self.schedule_scan()
            return
        if not self.root:
            self.locate.setToolTip(tr("Укажите папку osu!stable"))
            return
        e.collection_root = self.root
        self.scanning = True

        self.rescan.setEnabled(False)
        self.locate.setEnabled(False)
        self.update_buttons()
        collections = self.collections.isChecked()
        self.background(lambda:e.refresh_library(self.root,collections),self.scanned)

    def scanned(self,result,error):
        self.scanning = False
        self.last_scan = time.monotonic()
        self.rescan.setEnabled(True)
        self.locate.setEnabled(True)
        if error:
            self.message.setText(tr("Ошибка чтения Songs"))
            self.locate.setToolTip(tr(error))
            self.update_buttons()
            return
        folder,count = result
        self.settings.setValue("game",str(self.root))

        self.locate.setToolTip(str(folder))

        if self.watcher.directories():
            self.watcher.removePaths(self.watcher.directories())
        self.watcher.addPath(str(folder))
        follow = self.count.value()==len(self.selection)
        self.selection = {k:v for k,v in self.selection.items() if k not in e.installed}
        if follow:
            self.count.setValue(len(self.selection))
        self.filter()
        self.filter_farm()
        self.render()
        self.ensure_results()

    def header_hover(self,column):
        sortable = (column in HEADER_SORTS and self.tab==0) or (column in FARM_SORTS and self.tab==3)
        cursor = Qt.PointingHandCursor if sortable and not self.target else Qt.ArrowCursor
        self.table.horizontalHeader().viewport().setCursor(cursor)

    def header_clicked(self,column):
        if column in FARM_SORTS and self.tab==3:
            self.farm_order = column if self.farm_order==-column else -column
            self.filter_farm()
            self.table.scrollToTop()
        elif column in HEADER_SORTS and self.tab==0 and not self.target:
            descending,ascending = HEADER_SORTS[column]
            self.sort.setCurrentIndex(ascending if self.sort.currentIndex()==descending else descending)

    def preference_fields(self):
        return {
            "mode": self.mode, "durationMin": self.duration[0], "durationMax": self.duration[1],
            "starsMin": self.stars[0], "starsMax": self.stars[1],
            "bpmMin": self.bpm[0], "bpmMax": self.bpm[1],
            "minPlays": self.min_plays, "minDays": self.min_days,
            "hideOwned": self.hide_owned, "sort": self.sort, "method": self.method,
            **{f"status/{key}": box for key,box in self.statuses.items()},
        }

    def restore_preferences(self):
        if not self.settings.contains("search/durationMin"):
            legacy = self.settings.value("search/duration",0,type=int)
            low,high = {1:(0,119),2:(120,239),3:(240,86400)}.get(legacy,(0,86400))
            self.duration[0].setValue(low)
            self.duration[1].setValue(high)
        for key,widget in self.preference_fields().items():
            path = "search/"+key
            if not self.settings.contains(path):
                continue
            widget.blockSignals(True)
            try:
                if isinstance(widget,QCheckBox):
                    widget.setChecked(self.settings.value(path,type=bool))
                elif isinstance(widget,QComboBox):
                    index = self.settings.value(path,type=int)
                    if 0<=index<widget.count():
                        widget.setCurrentIndex(index)
                else:
                    value = self.settings.value(path,type=type(widget.value()))
                    if widget.minimum()<=value<=widget.maximum():
                        widget.setValue(value)
            except (TypeError,ValueError,OverflowError):
                continue
            finally:
                widget.blockSignals(False)
        self.popular = self.sort.currentIndex() in HEADER_SORTS[4]

    def save_preferences(self):
        for key,widget in self.preference_fields().items():
            if isinstance(widget,QCheckBox):
                value = widget.isChecked()
            elif isinstance(widget,QComboBox):
                value = widget.currentIndex()
            else:
                value = widget.value()
            self.settings.setValue("search/"+key,value)
        self.settings.sync()

    def reset_filters(self):
        if self.presets.currentIndex():
            self.input.clear()
            self.presets.setCurrentIndex(0)
        for w in self.filters:
            w.blockSignals(True)
        for check in self.statuses.values():
            check.setChecked(False)
        self.mode.setCurrentIndex(0)
        for a,b in [self.stars,self.bpm,self.duration]:
            a.setValue(0)
            b.setValue(b.maximum())
        self.min_days.setValue(0)
        self.min_plays.setValue(0)
        self.hide_owned.setChecked(True)
        for w in self.filters:
            w.blockSignals(False)
        self.change_filters()

    def change_sort(self):
        order = self.sort.currentIndex()
        if self.catalog_sort != CATALOG_SORTS.get(order):
            self.save_preferences()
            self.start_search()
        else:
            self.change_filters()

    def change_filters(self):
        self.fetch_timer.stop()
        self.save_preferences()
        if self.catalog_filters != self.search_filters() or self.query!=self.input.text().strip():
            self.start_search()
            return
        self.batch_start = self.offset
        self.filter()
        self.goal = SEARCH_BATCH
        self.switch(0)
        self.table.scrollToTop()
        self.ensure_results()

    def search_filters(self):
        mode = self.mode.currentIndex()
        statuses = tuple(key for key, box in self.statuses.items() if box.isChecked())
        return dict(mode=None if mode==4 else mode, statuses=statuses)

    def filter(self):
        mode = self.mode.currentIndex()
        statuses = {k for k,w in self.statuses.items() if w.isChecked()}
        shortest,longest = [w.value() for w in self.duration]
        lo,hi = [w.value() for w in self.stars]
        slow,fast = [w.value() for w in self.bpm]
        minimum = self.min_plays.value()
        days = self.min_days.value()
        cutoff = (date.today()-timedelta(days=days)).isoformat()
        rows = []
        source = self.catalog if self.preview is None else self.preview
        for key,item in source.items():
            if (item.get("plays") or 0)<minimum:
                continue
            if days and (not item.get("submitted") or item["submitted"]>cutoff):
                continue
            if self.popular and key in self.pending:
                continue
            if self.hide_owned.isChecked() and key in e.installed:
                continue
            if statuses and item["status"] not in statuses:
                continue
            valid = [(s,b,t,bid,name) for m,s,b,t,bid,name in item["diffs"] if (mode==4 or mode==m)
                     and lo<=s<=hi and slow<=b<=fast and shortest<=t<=longest]
            if valid:
                stars,bpm,sec,bid,name = max(valid)
                rows.append(dict(item,stars=stars,bpm=bpm,sec=sec,bid=bid,version=name))
        order = self.sort.currentIndex()
        if order in CATALOG_SORTS:
            field = {4:"plays",8:"plays",5:"favourites",9:"favourites",6:"submitted",7:"submitted"}[order]
            descending = order in (4,5,6)
            missing = (" " if descending else "9999") if field=="submitted" else (-1 if descending else float("inf"))
            rows.sort(key=lambda m:m[field] if m.get(field) not in (None,"") else missing,reverse=descending)
        elif order:
            rows.sort(key=lambda m:m["bpm" if order==3 else "stars"],reverse=order!=2)
        self.filtered = rows


    def start_search(self):
        self.generation += 1
        self.preview_timer.stop()
        self.preview = None
        if self.catalog_index!=e.SMALL_PAGE:
            self.catalog_index = 0
        self.busy = False
        self.popular = self.sort.currentIndex() in HEADER_SORTS[4]
        self.catalog_sort = CATALOG_SORTS.get(self.sort.currentIndex())
        self.catalog_filters = self.search_filters()
        self.query = self.input.text().strip()
        self.offset = 0
        self.sayobot_cursor = 0
        self.batch_start = 0
        self.goal = SEARCH_BATCH
        self.failed = False
        self.fetch_timer.stop()
        self.table.scrollToTop()
        self.catalog.clear()
        self.filtered.clear()
        self.exhausted = False
        self.render()
        self.load()

    def search_params(self):
        return dict(query=self.query,offset=self.offset,sort=self.catalog_sort,**self.catalog_filters)

    def preview_local(self):
        if not self.busy or self.offset or self.target or self.tab!=0:
            return
        generation = self.generation
        params = self.search_params()
        def done(rows,error):
            if (error or generation!=self.generation or not self.busy or self.offset
                    or self.catalog_index==e.LOCAL or self.target or self.tab!=0):
                return
            self.preview = {m["id"]:m for m in rows}
            self.filter()
            if self.filtered:
                self.render()
            else:
                self.preview = None
        self.background(lambda:e.local_search(**params),done)

    def load_more(self):
        self.batch_start = self.offset
        self.goal = len(self.filtered)+SEARCH_BATCH
        self.load()

    def scrolled(self):
        if self.tab or self.target or self.exhausted or self.busy or self.failed:
            return
        bar = self.table.verticalScrollBar()
        if bar.maximum() and bar.maximum()-bar.value()<6*78 and len(self.filtered)>=self.goal:
            self.batch_start = self.offset
            self.goal = len(self.filtered)+SEARCH_BATCH
            self.fetch_timer.start(100)

    def needs_more(self):
        return (not self.failed and not self.exhausted and len(self.filtered)<self.goal
                and self.offset-self.batch_start<SCAN_LIMIT)

    def empty_text(self):
        if self.tab==3:
            if self.farm_loading:
                return tr("Загружаю фарм-карты…")
            if self.farm is None:
                return tr("Ошибка загрузки фарма. Откройте вкладку ещё раз.")
        elif self.failed:
            return tr("Ошибка поиска. ").strip()
        elif self.busy or self.fetch_timer.isActive() or self.target:
            return tr("Загружаю результаты…")
        return tr("Ничего не найдено")

    def ensure_results(self):
        if not self.tab and not self.target and self.needs_more():
            self.load()

    def search_timed_out(self):
        self.generation += 1
        self.use_local_catalog(tr("Время ожидания истекло."))

    def use_local_catalog(self,reason):
        self.search_timeout.stop()
        self.fetch_timer.stop()
        self.catalog_error = reason
        self.preview_timer.stop()
        # Local results have a different order. Restart paging and merge by set ID.
        self.offset = self.batch_start = 0
        self.catalog_index = e.LOCAL
        self.busy = False
        self.load()

    def retry_loading(self):
        if self.catalog_index==e.LOCAL:
            self.start_search()
            return
        self.failed = False
        self.load()

    def load(self):
        if self.busy or self.exhausted:
            return
        self.busy = True
        self.failed = False
        self.fetch_timer.stop()
        if self.catalog_index!=e.LOCAL:
            self.search_timeout.start(14000)
            if not self.offset and not self.target:
                self.preview_timer.start(600)
        self.table.viewport().update()
        if self.tab==0:
            self.message.setText(tr("Загружаю результаты…") if self.filtered else "")
        self.update_buttons()
        params = self.search_params()
        generation = self.generation
        preferred = self.catalog_index
        cursor = self.sayobot_cursor
        def done(result,error):
            if generation!=self.generation:
                return
            if error:
                if preferred==e.LOCAL:
                    self.received(None,e.CATALOG_ERROR)
                else:
                    self.use_local_catalog(error)
                return
            rows,self.catalog_index,self.sayobot_cursor = result
            self.received(rows,None)
        self.background(lambda:e.search_page(params,preferred,cursor),done)

    def received(self,data,error):
        self.preview_timer.stop()
        self.preview = None
        self.search_timeout.stop()
        self.busy = False
        self.failed = bool(error)
        if error:
            self.send_after_fill = False
            self.target = None
            if self.tab==0:
                self.message.setText(tr("Ошибка поиска. ") + tr(error)[:95])
        else:
            self.offset += len(data)
            if self.catalog_index==e.LOCAL:
                for item in data:
                    self.catalog.setdefault(item["id"],item)
                self.exhausted = len(data)<e.LOCAL_SIZE
            else:
                before = len(self.catalog)
                self.catalog.update((m["id"],m) for m in data)
                if self.catalog_index==e.SAYOBOT:
                    self.exhausted = not self.sayobot_cursor
                else:
                    page_size = e.SMALL_SIZE if self.catalog_index==e.SMALL_PAGE else e.PAGE_SIZE
                    self.exhausted = len(data)<page_size or len(self.catalog)==before
            self.filter()
            if self.tab==0:
                self.message.clear()
                if not self.exhausted and len(self.filtered)<self.goal and not self.needs_more():
                    self.message.setText((f"Checked {fmt(self.offset)} sets. Load more to continue." if language.ENGLISH else "Проверено "+fmt(self.offset)+" наборов. Можно продолжить поиск."))
        self.render()
        if self.target:
            QTimer.singleShot(650,self.complete_selection)
        elif self.tab==0 and self.needs_more():
            self.fetch_timer.start(400)

    def autofill(self):
        if self.target:
            self.send_after_fill = False
            self.target = None
            self.update_buttons()
            return
        if self.count.value() <= len(self.selection):
            self.message.setText(tr("Уже выбрано ") + fmt(len(self.selection)))
            return
        if self.scanning or not e.library_ready.is_set():
            return
        self.target = self.count.value()
        self.fill_checkpoint = self.offset
        self.fill_available = -1
        if self.input.text().strip()!=self.query:
            self.start_search()
        else:
            self.complete_selection()

    def complete_selection(self):
        if not self.target or self.busy:
            return
        if self.scanning:
            QTimer.singleShot(500,self.complete_selection)
            return
        need = self.target - len(self.selection)
        pool = [m for m in self.filtered if self.available(m["id"]) and m["id"] not in self.selection]
        shuffle = not self.popular and (not self.selection or self.method.currentIndex()==0)
        if len(pool)>self.fill_available:
            self.fill_checkpoint = self.offset
            self.fill_available = len(pool)
        if not self.exhausted and len(pool)<need and self.offset-self.fill_checkpoint>=SCAN_LIMIT:
            self.target = None
            self.send_after_fill = False
            self.message.setText(tr("Нет новых совпадений. Измените фильтры или загрузите ещё."))
            self.render()
            return
        if not self.exhausted and self.offset-self.fill_checkpoint<SCAN_LIMIT and len(pool) < (max(100,need*2) if shuffle else need):
            self.load()
            return
        if need>len(pool):
            self.message.setText(tr("Доступно всего ") + fmt(len(pool)+len(self.selection)))
        elif need>0 and e.library_ready.is_set():
            chosen = random.sample(pool,need) if shuffle else pool[:need]
            self.selection.update((m["id"],dict(m,chosen={m["bid"]})) for m in chosen)
            self.message.setText(tr("Выбрано ") + fmt(len(self.selection)))
        should_send = self.send_after_fill and len(self.selection)==self.target
        self.target = None
        self.send_after_fill = False
        self.render()
        if should_send:
            self.enqueue()

    def switch(self,index):
        previous = self.tab
        self.scroll_positions[previous] = self.table.verticalScrollBar().value()
        self.table.motion.stop()
        self.tab = index
        if index==3 and self.farm is not None:
            self.filter_farm()
        for i,b in self.nav.items():
            b.setChecked(i==index)
        self.title.setText([tr("Результаты"),tr("Выбранные"),tr("Очередь"),tr("Фарм"),tr("История")][index])
        self.title.setVisible(index!=3)
        self.hint.setVisible(index!=3)
        self.farm_bar.setVisible(index==3)
        if index!=3:
            self.farm_ranges.hide()
            self.farm_summary.hide()
        if index==3 and self.farm is None:
            self.load_farm()
        if index==4:
            self.history = [dict(id=k,title=t,artist=a,history=True,
                                 time=datetime.fromtimestamp(ts).strftime("%d.%m.%Y %H:%M") if ts else "—",
                                 count=n) for k,t,a,ts,n in e.api("history",{})]
        self.searchbar.setVisible(index==0)
        if index!=0:
            self.panel.hide()
        self.update_summary()
        self.actions.setVisible(index==2)
        self.transfer.setVisible(index==2)
        self.sort.setVisible(index==0)
        self.open.setVisible(index==2)
        self.all.setVisible(index in (0,1))
        self.message.clear()
        if index==4 and not self.history:
            self.message.setText(tr("История пока пуста."))
        self.render()
        self.table.verticalScrollBar().setValue(self.scroll_positions[index])
        if index!=previous:
            self.transition.stop()
            self.opacity.setEnabled(True)
            self.transition.start()
            self.ensure_results()

    def update_connection_hint(self):
        prefix = ""
        if self.tab==0 and self.failed:
            prefix = tr("Основной каталог недоступен.")
        elif self.tab==3 and self.farm is None and not self.farm_loading:
            prefix = tr("Не удалось загрузить фарм-карты.")
        elif self.tab==2 and any(job["state"]=="error" and e.network_failure(job["reason"]) for job in self.jobs):
            prefix = tr("Не удалось скачать карты.")
        self.connection_hint.setText(prefix+" "+tr(VPN_HINT) if prefix else "")
        self.connection_hint.setVisible(bool(prefix))

    def refresh_jobs(self):
        state = e.api("jobs",{})
        status = e.collection_status
        if status == "saved":
            e.collection_status = ""
            self.saved_until = time.monotonic()+8
        if status == "waiting":
            message = tr("Коллекции ждут закрытия osu!. Оставьте osumap открытым до подтверждения.")
        elif status == "error":
            message = tr("Не удалось обновить коллекции. Повторим автоматически.")
        elif time.monotonic() < getattr(self,"saved_until",0):
            message = tr("Коллекции обновлены. Можно запускать osu!.")
        else:
            message = ""
        self.collection_banner.setText(message)
        self.collection_banner.setVisible(bool(message))
        self.pause.setText(tr("Продолжить") if state["paused"] else tr("Пауза"))
        counts = state["counts"]
        self.cancel.setEnabled(any(counts.get(k) for k in ("active","wait","error")))
        stats = state["transfer"]
        if stats["total"]:
            eta = stats["eta"]
            remaining = f"{eta//60}:{eta%60:02}" if eta is not None else "—"
            speed = stats["speed"]/1048576
            unit = "MB/s" if language.ENGLISH else "МБ/с"
            self.transfer.setText(f"{stats['finished']} / {stats['total']}   ·   {stats['percent']}%   ·   "
                                  f"{speed:.2f} {unit}   ·   ETA {remaining}")
        else:
            self.transfer.clear()
        if counts.get("sent") and self.root and not self.scanning and time.monotonic()-self.last_scan>45:
            self.scan()
        self.nav[2].setText(tr("Очередь    ") + fmt(sum(counts.get(k,0) for k in ["wait","active","error","sent"])))
        self.jobs = [dict(id=k,title=t,artist=a,state=s,reason=r) for k,t,a,s,r in state["jobs"]]
        if self.tab in (0,3) and any(j["id"] in self.pending and j["state"]=="error"
                                   and e.network_failure(j["reason"]) for j in self.jobs):
            self.message.setText(tr("Не удалось скачать карты.")+" "+tr(VPN_HINT))
        pending = {j["id"] for j in self.jobs if j["state"] in ("sent","active","wait")}
        changed = pending != self.pending
        self.pending = pending
        if changed and self.popular:
            self.filter()
        if changed or self.tab==2:
            self.render()

    def command(self,name,data=None):
        e.api(name,data)
        self.refresh_jobs()
        if name=="cancel":
            self.message.setText(tr("Отменены ожидающие и текущие загрузки."))

    def available(self,key):
        return key not in e.installed and key not in self.pending

    def update_buttons(self):
        count = len(self.selection)
        ready = e.library_ready.is_set() and not self.scanning
        if count:
            self.show_sidebar = False
        self.bottom.setVisible((self.tab==0 and bool(count or self.show_sidebar or self.target))
                               or (self.tab==3 and bool(count)))
        self.quantity.setVisible(self.tab==0 and self.bottom.isHidden())
        self.close_panel.setVisible(not count and not self.target)
        self.presets.setEnabled(not self.target)
        self.basket_title.setText(tr("Выбранные   ")+fmt(count))
        self.empty.setVisible(not count)
        self.basket.setVisible(bool(count))
        wanted = self.count.value()
        extra = wanted-count
        if self.tab==3:
            self.explain.setText(tr("Звёзды в таблице учитывают моды. В osu! их нужно включить вручную."))
        elif extra<0:
            self.explain.setText(tr("Уберите лишние карты из списка или увеличьте количество."))
        elif self.popular and (extra or not count):
            self.explain.setText(tr("Добавим карты с наибольшим числом игр.") if self.sort.currentIndex()==4
                                 else tr("Добавим карты с наименьшим числом игр."))
        elif count and extra:
            mode = tr("случайно") if not self.method.currentIndex() else tr("по порядку")
            self.explain.setText(f"Add {fmt(extra)} more {mode}." if language.ENGLISH else f"Сохраним выбранные карты и добавим ещё {fmt(extra)} {mode}.")
        elif count:
            self.explain.setText(tr("Увеличьте количество, чтобы дополнить подборку."))
        else:
            self.explain.setText(tr("Если ничего не выбрано, карты добавятся случайным образом."))
        self.send.setEnabled(bool(wanted and extra>=0 and ready and not self.target and (not self.busy or not extra) and (self.tab!=3 or not extra)))
        self.clear.setEnabled(bool((count or wanted) and not self.target))
        self.fill.setText(tr("Остановить подбор") if self.target else tr("Подобрать случайно") if not count and not self.popular else tr("Дополнить подборку"))
        self.fill.setVisible(self.tab!=3 and bool(self.target or extra>0))
        self.fill.setEnabled(bool(self.target or (ready and not self.busy)))
        self.retry_search.setVisible((self.failed or self.catalog_index==e.LOCAL) and self.tab==0)
        self.retry_search.setEnabled(not self.target and not self.busy)
        self.more.setVisible(self.tab==0 and not self.failed and not self.exhausted)
        self.more.setEnabled(not self.busy and not self.target)
        self.find.setEnabled(not self.target and (not self.busy or self.preview is not None))
        self.all.setEnabled(bool(ready and self.filtered and not self.target))
        for w in [*self.filters,self.reset,self.sort,self.count,self.method,self.input]:
            w.setEnabled(not self.target)
        self.count.setEnabled(not self.target and self.tab!=3)
        self.locate.setEnabled(not self.scanning and not self.pending)
        self.method.setVisible(not self.popular)
        self.top_method.setVisible(self.popular)
        self.update_summary()

    def render(self):
        self.update_connection_hint()
        queue = self.tab==2
        data = (self.filtered,list(self.selection.values()),self.jobs,self.farm_rows,self.history)[self.tab]
        if self.tab==3:
            self.farm_label.setText(tr("Фарм"))
        if self.tab==0:
            suffix = {1:" · Mino",e.SAYOBOT:" · Sayobot",e.LOCAL:tr(" · Локальный каталог")}.get(self.catalog_index,"")
            if self.preview is not None:
                self.hint.setText(fmt(len(data))+tr(" · Локально, ищу онлайн…"))
            else:
                self.hint.setText(f"{fmt(len(data))} / {fmt(len(self.catalog))}"+suffix)
            if self.catalog_index==e.LOCAL:
                self.hint.setToolTip(tr("Онлайн-поиск недоступен. Ищу по встроенному каталогу, включая теги.")+"\n"+self.catalog_error)
            else:
                self.hint.setToolTip(tr("Сортировка среди загруженных карт") if self.catalog_index in (1,e.SAYOBOT) else "")
        else:
            self.hint.setText(fmt(len(data)))
        self.visible = data
        self.table.setColumnHidden(8,self.tab!=3)
        for column in (0,5,6,7,9):
            self.table.setColumnHidden(column,queue or self.tab==4)
        self.table.display(data,queue)
        if self.tab==0:
            for i,item in enumerate(data):
                if item["id"] in self.expanded:
                    self.table.setRowHeight(i,78+len(item["diffs"])*26)
                elif self.table.rowHeight(i)!=78:
                    self.table.setRowHeight(i,78)
        else:
            self.table.verticalHeader().setDefaultSectionSize(78)
        self.table.model().headerDataChanged.emit(Qt.Horizontal,0,10)
        self.table.resize_columns()
        self.request_pp()
        self.selection_changed()
        self.update_buttons()

    def cover(self,key):
        if key in self.covers:
            return self.covers[key]
        if key in self.loading:
            return
        self.loading.add(key)
        req = QNetworkRequest(QUrl(f"https://assets.ppy.sh/beatmaps/{key}/covers/list@2x.jpg"))
        req.setTransferTimeout(12000)
        reply = self.network.get(req)
        def received():
            pix = QPixmap()
            pix.loadFromData(reply.readAll())
            reply.deleteLater()
            self.loading.discard(key)
            if len(self.covers)>600:
                self.covers.pop(next(iter(self.covers)))
            self.covers[key] = pix
            self.table.viewport().update()
            self.basket.viewport().update()
        reply.finished.connect(received)

    def is_selected(self,m):
        selected = self.selection.get(m["id"])
        return selected is not None and m["bid"] in selected["chosen"]

    def set_selected(self,m,on):
        if self.target or not self.available(m["id"]):
            return
        if on:
            selected = self.selection.setdefault(m["id"],dict(m,chosen=set()))
            selected["chosen"].add(m["bid"])
            selected.get("farm_ids",set()).discard(m["bid"])
        else:
            selected = self.selection.get(m["id"])
            if selected:
                selected["chosen"].discard(m["bid"])
                selected.get("farm_ids",set()).discard(m["bid"])
                if not selected["chosen"]:
                    self.selection.pop(m["id"])
        self.count.setValue(len(self.selection))

    def click(self,i,col):
        m = self.visible[i]
        key = m["id"]
        line = getattr(self.table,"detail_line",None)
        if self.tab==0 and key in self.expanded and line is not None:
            if self.target or not self.available(key) or line>=len(m["diffs"]):
                return
            _,stars,bpm,sec,bid,name = sorted(m["diffs"],key=lambda d:d[1],reverse=True)[line]
            selected = self.selection.get(key)
            if selected:
                self.toggle_difficulty(selected,bid,bid not in selected["chosen"])
                if not selected["chosen"]:
                    self.selection.pop(key)
                    self.count.setValue(len(self.selection))
            else:
                self.set_selected(dict(m,stars=stars,bpm=bpm,sec=sec,bid=bid,version=name),True)
            self.selection_changed()
        elif col==self.table.model().columnCount()-1:
            self.open_site(key)
        elif col==9 and self.tab in (0,3):
            self.quick_download(m)
        elif self.tab==0 and col==3:
            if key in self.expanded:
                self.expanded.remove(key)
            else:
                self.expanded.add(key)
            self.render()
        elif self.tab==4:
            return
        elif self.tab==3:
            self.select_farm(m)
        elif self.tab==2:
            if col==4 and m["state"]!="active":
                self.command("resend" if m["state"]=="sent" else "remove",key)
        else:
            self.set_selected(m,not self.is_selected(m))
            self.selection_changed()

    def selection_changed(self):
        self.table.viewport().update()
        self.draw_basket()
        self.basket.viewport().update()
        if self.tab==0:
            all_selected = bool(self.visible) and all(self.is_selected(m) or not self.available(m["id"]) for m in self.visible)
            self.all.setText(tr("Снять выбор") if all_selected else tr("Выбрать загруженные"))

    def request_pp(self):
        if self.tab!=0 or not hasattr(self,"visible"):
            return
        start = max(0,self.table.rowAt(0))
        for m in self.visible[start:start+self.table.height()//78+2]:
            if "bid" not in m:
                continue
            bid = m["bid"]
            if bid in self.pp_values or bid in self.pp_pending:
                continue
            if len(self.pp_pending)>=2:
                break
            self.pp_pending.add(bid)
            self.background(lambda bid=bid:pp.pp(bid),lambda data,error,bid=bid:self.pp_ready(bid,data))

    def pp_ready(self,bid,value):
        self.pp_pending.discard(bid)
        self.pp_values[bid] = value
        if len(self.pp_values)>4096:
            self.pp_values.pop(next(iter(self.pp_values)))
        self.table.viewport().update()
        self.request_pp()

    def load_farm(self):
        if self.farm_loading:
            return
        self.farm_loading = True
        self.farm_timeout.start(60000)
        self.farm_generation += 1
        generation = self.farm_generation
        self.background(pp.farm_catalog,lambda data,error:
                        self.farm_ready(data,error) if self.farm_loading and generation==self.farm_generation else None)

    def farm_ready(self,rows,error):
        self.farm_timeout.stop()
        self.farm_loading = False
        if error:
            if self.tab==3:
                self.update_connection_hint()
                self.message.clear()
                self.table.viewport().update()
            return
        self.farm = rows
        if self.tab==3:
            self.message.clear()
        self.filter_farm()

    def toggle_farm_ranges(self):
        self.farm_ranges.setVisible(self.farm_ranges.isHidden())
        self.farm_summary.setVisible(self.farm_ranges.isHidden() and bool(self.farm_summary.text()))

    def reset_farm(self):
        for low,high in self.farm_ranges.fields.values():
            low.setValue(0)
            high.setValue(high.maximum())
        for check in self.mod_buttons.values():
            check.blockSignals(True)
            check.setChecked(False)
            check.blockSignals(False)
        self.farm_query.clear()
        self.farm_order = 0
        self.filter_farm()

    def filter_farm(self):
        if self.farm is None:
            return
        query = self.farm_query.text().strip().casefold()
        mods = sum(k for k,v in self.mod_buttons.items() if v.isChecked())
        bounds = self.farm_ranges.bounds()
        active = []
        for key,(low,high) in self.farm_ranges.fields.items():
            if low.value() or high.value()!=high.maximum():
                unit = {"pp":"pp","stars":"★","bpm":"BPM","sec":tr("Длина")}[key]
                span = f"{low.text()}–{high.text()}"
                active.append(f"{unit} {span}" if key=="sec" else f"{span} {unit}")
        self.farm_summary.setText("   ·   ".join(active))
        self.farm_summary.setVisible(bool(active) and self.tab==3 and self.farm_ranges.isHidden())
        self.farm_toggle.setText(tr("Фильтры") + (f"  {len(active)}" if active else ""))
        hide_owned = self.farm_hide_owned.isChecked()
        self.farm_rows = [m for m in self.farm if m["mods"] & mods == mods
                          and (not hide_owned or m["id"] not in e.installed)
                          and all(lo<=m[key]<=hi for key,(lo,hi) in bounds.items())
                          and (not query or query in (m["artist"]+" "+m["title"]+" "+m["version"]).casefold())]
        if self.farm_order:
            field = FARM_SORTS[abs(self.farm_order)]
            self.farm_rows.sort(key=lambda m:m[field],reverse=self.farm_order<0)
        if self.tab==3:
            self.message.clear()
            self.render()
            self.table.scrollToTop()

    def select_farm(self,item):
        key,bid = item["id"],item["bid"]
        if self.target or not self.available(key):
            return
        selected = self.selection.get(key)
        if selected and bid in selected["chosen"]:
            selected["chosen"].remove(bid)
            selected.get("farm_ids",set()).discard(bid)
            if not selected["chosen"]:
                del self.selection[key]
        else:
            if not selected:
                known = self.catalog.get(key)
                selected = dict(item,chosen=set(),from_farm=True,diffs=list(known["diffs"]) if known else [],partial=not known)
                self.selection[key] = selected
            if not any(d[4]==bid for d in selected["diffs"]):
                selected["diffs"] = [*selected["diffs"],(0,item["stars"],item["bpm"],item["sec"],bid,item["version"])]
                selected["partial"] = True
            selected["chosen"].add(bid)
            selected.setdefault("farm_ids",set()).add(bid)
            if selected.get("partial") and key not in self.details_loading:
                self.details_loading.add(key)
                def done(data,error):
                    self.details_loading.discard(key)
                    current = self.selection.get(key)
                    if not current or not current.get("partial"):
                        return
                    if not error and current["chosen"].issubset(d[4] for d in data["diffs"]):
                        current["diffs"] = data["diffs"]
                        current.pop("partial",None)
                        if self.message.text()==tr("Загружаю сложности…"):
                            self.message.clear()
                    else:
                        self.message.setText(tr("Не удалось получить все сложности."))
                    self.basket.viewport().update()
                preferred = self.catalog_index
                self.background(lambda:e.get_set(key,preferred),done)
        self.count.setValue(len(self.selection))
        self.selection_changed()

    def select_loaded(self):
        available = [m for m in self.visible if self.available(m["id"])]
        on = any(not self.is_selected(m) for m in available)
        if on:
            for m in available:
                if not self.is_selected(m):
                    self.selection.setdefault(m["id"],dict(m,chosen=set()))["chosen"].add(m["bid"])
        else:
            for m in available:
                self.selection.pop(m["id"],None)
        self.count.setValue(len(self.selection))
        self.render()

    def clear_selection(self):
        self.selection.clear()
        self.count.setValue(0)
        self.selection_changed()

    def enqueue(self):
        if self.count.value()>len(self.selection):
            self.send_after_fill = True
            self.autofill()
            return
        batch = [dict(m,video=self.video.isChecked(),collections=self.collections.isChecked()) for m in self.selection.values() if self.available(m["id"])]
        if not batch:
            return
        e.api("add",batch)
        self.selection.clear()
        self.count.setValue(0)
        self.refresh_jobs()
        self.switch(2)

    def quick_download(self,item):
        key = item["id"]
        if self.target or not self.available(key):
            return
        if not e.library_ready.is_set() or self.scanning:
            self.message.setText(tr("Проверяю карты…") if self.scanning else tr("Укажите папку osu!stable"))
            return
        e.api("quick",[dict(item,chosen={item["bid"]},video=self.video.isChecked(),
                            collections=self.collections.isChecked(),farm_ids={item["bid"]} if self.tab==3 else set())])
        if self.selection.pop(key,None):
            self.count.setValue(max(len(self.selection),self.count.value()-1))
        self.refresh_jobs()

    def closeEvent(self,event):
        self.save_preferences()
        e.stopping.set()
        event.accept()


def main():
    app = QApplication(sys.argv)
    app.setWindowIcon(QIcon(str(e.ROOT/"assets"/"osumap.ico")))
    e.DATA.mkdir(exist_ok=True)
    lock = QLockFile(str(e.DATA/"desktop.lock"))
    if not lock.tryLock(0):
        QMessageBox.information(None,"osumap",tr("Приложение уже запущено."))
        return
    for folder in e.DATA.glob("update-????????"):
        if (folder/"osumap-updater.exe").is_file() and not folder.is_symlink() and not folder.is_junction() and (
                time.time()-folder.stat().st_mtime > 86400 or len(list(folder.iterdir())) == 1):
            updater.cleanup(folder)
    e.initialize()
    fonts = e.ROOT/"assets"/"fonts"
    QFontDatabase.addApplicationFont(str(fonts/"Manrope.ttf"))
    QFontDatabase.addApplicationFont(str(fonts/"Inter.ttf"))
    app.setStyle("Fusion")
    font = QFont("Inter")
    font.setHintingPreference(QFont.PreferFullHinting)
    font.setStyleStrategy(QFont.PreferAntialias)
    app.setFont(font)
    app.setStyleSheet(STYLE)
    window = Window()
    window.show()
    watcher = threading.Thread(target=e.collection_worker,daemon=True)
    watcher.start()
    thread = threading.Thread(target=e.worker,daemon=True)
    thread.start()
    app.exec()
    e.stopping.set()
    thread.join(38)
    watcher.join(5)


if __name__=="__main__":
    main()
