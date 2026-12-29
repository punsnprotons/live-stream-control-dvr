"""Presentation widgets for the setup and playback screens."""
from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (QColor, QFont, QIcon, QImage, QLinearGradient, QPainter,
                           QPainterPath, QPen, QPixmap, QPolygonF, QRadialGradient)
from PySide6.QtWidgets import QComboBox, QSizePolicy, QWidget

STYLE = """
QWidget {color:#1d1d20; font-size:15px;}
QWidget#window,QDialog,QMessageBox {background:#fbfbfd;}
QLabel {background:transparent;}
QLabel#brand {font-size:17px;font-weight:650;}
QLabel#title {font-size:33px;font-weight:700;letter-spacing:-0.7px;}
QLabel#note {color:#676971;font-size:15px;}
QLabel#small {color:#676971;font-size:13px;}
QLabel#heading {font-size:20px;font-weight:650;}
QLabel#code {font-family:Menlo,Consolas,monospace;font-size:24px;font-weight:600;letter-spacing:1px;}
QLabel#badge {background:#e5f0ff;color:#0767ce;font-weight:650;border-radius:9px;}
QLabel#alert {color:#a04b00;background:#fff3df;padding:8px 12px;border-radius:8px;font-size:14px;}
QLabel#clock {font-size:14px;font-weight:600;}
QFrame#entry {background:#fff;border:1px solid #d4d5db;border-radius:13px;}
QFrame#entry[focus="true"] {border:2px solid #3593f8;}
QFrame#switch {background:#eaeaf0;border-radius:12px;}
QFrame#rule {background:#e3e4e9;}
QFrame#toolbar {background:#fbfbfd;}
QPushButton, QComboBox, QSpinBox {border:none;background:#efeff3;min-height:22px;padding:8px 13px;border-radius:9px;font-size:14px;font-weight:550;}
QPushButton {padding:8px 14px;}
QPushButton:hover, QComboBox:hover {background:#e4e5ec;}
QPushButton:pressed {background:#dcdee6;}
QPushButton:disabled,QComboBox:disabled {color:#92949e;}
QPushButton#role {background:transparent;color:#5a5c64;font-size:15px;}
QPushButton#role:checked {background:white;color:#17171c;}
QPushButton#primary {background:#0676ee;color:white;min-height:34px;border-radius:12px;font-size:16px;font-weight:600;}
QPushButton#primary:hover {background:#076bd5;}
QPushButton#primary:pressed {background:#055eb9;}
QPushButton#primary:disabled {background:#e3e9f1;color:#838fa2;}
QPushButton#plain, QPushButton#network, QPushButton#stop, QPushButton#paste {background:transparent;padding:6px 10px;}
QPushButton#plain:hover, QPushButton#network:hover {background:#ebebf0;}
QPushButton#network {font-size:14px;font-weight:500;}
QPushButton#stop {color:#c33530;}
QPushButton#stop:hover {background:#ffeae8;}
QPushButton#paste {color:#0067d9;}
QPushButton#paste:hover {background:#ebf4ff;}
QPushButton#step {padding:5px 8px;font-size:17px;}
QSpinBox {padding:6px 0px;}
QLineEdit {background:transparent; border:none; padding:0px; font-size:16px; selection-background-color:#c4e1ff; selection-color:#15161b;}

QComboBox {padding-right:32px;}
QComboBox::drop-down {border:none;width:0px;}
QComboBox QAbstractItemView {background:white;color:#1d1d20;selection-color:white;selection-background-color:#0676ee;}
QPushButton:focus:!pressed, QComboBox:focus, QSpinBox:focus {border:1px solid #3e9bff;}
QProgressBar {background:#dedfe6;border:none;border-radius:3px;}
QProgressBar::chunk {background:#087af5;border-radius:3px;}
"""

def glyph(name, color='#24252b', side=72):
    pix=QPixmap(side,side)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(side/24,side/24)
    ink=QColor(color)
    p.setPen(QPen(ink,1.8,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if name=='brand':
        for radius in (7.5,11):
            for start in (-45,135):
                p.drawArc(QRectF(12-radius,12-radius,radius*2,radius*2),start*16,90*16)
    if name in ('play','brand','youtube','dot','stop'):
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        if name=='dot':
            p.drawEllipse(QPointF(12,12),6,6)
        elif name=='stop':
            p.drawRoundedRect(5,5,14,14,3,3)
        else:
            if name=='youtube':
                p.drawRoundedRect(0,4,24,16,5,5)
                p.setBrush(Qt.white)
            if name=='play':
                p.translate(12,12)
                p.scale(1.65,1.65)
                p.translate(-12,-12)
            p.drawPolygon(QPolygonF([QPointF(9.5,7.7),QPointF(16.5,12),QPointF(9.5,16.3)]))
    elif name in ('sound','mute'):
        p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in ((2,9),(6,9),(11,5),(11,19),(6,15),(2,15))]))
        if name=='sound':
            for r in (5,9):
                p.drawArc(12-r,12-r,r*2,r*2,-40*16,80*16)
        else:
            p.drawLine(16,10,21,15)
            p.drawLine(16,15,21,10)
    elif name=='display':
        p.drawRoundedRect(2,4,20,14,2,2)
        p.drawLine(9,21,15,21)
        p.drawLine(12,18,12,21)
    elif name=='full':
        for x,y,i,j in ((3,3,6,6),(21,3,-6,6),(3,21,6,-6),(21,21,-6,-6)):
            p.drawLine(x,y,x+i,y)
            p.drawLine(x,y,x,y+j)
    elif name=='settings':
        for y,x in [(6,15),(12,8),(18,14)]:
            p.drawLine(2,y,x-3,y)
            p.drawLine(x+3,y,22,y)
            p.drawEllipse(QPointF(x,y),2.2,2.2)
    p.end()
    return QIcon(pix)


class Selector(QComboBox):
    def paintEvent(self,e):
        super().paintEvent(e)
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor('#64666e'),1.6,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
        x,y=self.width()-17,self.height()/2
        for direction in (-1,1):
            p.drawPolyline(QPolygonF([QPointF(x-3,y+direction*2),QPointF(x,y+direction*5),QPointF(x+3,y+direction*2)]))
        p.end()


class Laptops(QWidget):
    """The foreground screen is this laptop. Its neighbours reflect actual discovery."""
    def __init__(self):
        super().__init__()
        self.setFixedSize(412,132)
        self.roles=()
        self.found=set()

    def display(self, role, found, total=2):
        sides=[r for r in 'ABC' if r!=role]
        roles=(sides[0],role,sides[1]) if role else ('','You','')
        if total==1:
            roles=('','You','')
        elif total==2:
            roles=(sides[0],role) if role else ('','You')
        if (roles,found,total)!=(self.roles,self.found,getattr(self,"total",None)):
            self.total=total
            self.roles,self.found=roles,found
            self.update()

    def paintEvent(self,e):
        if not self.roles:
            return
        p=QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        layout=([(0,132,104,.82),(1,276,118,1)] if len(self.roles)==2 else
                [(0,90,99,.74),(2,322,99,.74),(1,206,118,1)])
        if self.total==1:layout=[(1,206,118,1)]
        for i,x,y,scale in layout:
            role=self.roles[i]
            enabled=role in self.found or i==1
            p.save()
            p.translate(x,y)
            p.scale(scale,scale)
            p.setPen(Qt.NoPen)
            p.save()
            p.scale(1,.1)
            shadow=QRadialGradient(0,23,116)
            shadow.setColorAt(0,QColor(24,29,47,72))
            shadow.setColorAt(1,QColor(24,29,47,0))
            p.setBrush(shadow)
            p.drawEllipse(QPointF(0,23),116,116)
            p.restore()
            p.setBrush(QColor('#a1a4aa'))
            p.drawRoundedRect(-83,-108,166,108,8,8)
            p.setBrush(QColor('#202127'))
            p.drawRoundedRect(-82,-107,164,107,7,7)
            p.save()
            clip=QPainterPath()
            clip.addRoundedRect(QRectF(-78,-103,156,98),4,4)
            p.setClipPath(clip)
            colors=[('#6ea2ee','#295bbf','#bddcff'),('#69c5ff','#0a52d3','#84d9ff'),('#a499fa','#5446c4','#c4bfff')][i]
            if not enabled:
                colors=('#ced3de','#8d98ac','#eff1f7')
            bg=QLinearGradient(-70,-104,70,-5)
            bg.setColorAt(0,QColor(colors[0]))
            bg.setColorAt(1,QColor(colors[1]))
            p.fillRect(-80,-105,160,102,bg)
            for j in range(3):
                wave=QPainterPath(QPointF(-86,-30+j*10))
                wave.cubicTo(-10,-122+j*32,28,4-j*8,86,-115+j*28)
                wave.lineTo(86,5)
                wave.lineTo(-86,5)
                wave.closeSubpath()
                face=QLinearGradient(-25,-72+j*20,12,-6)
                edge=QColor(colors[2])
                edge.setAlpha(165)
                face.setColorAt(0,edge)
                face.setColorAt(1,QColor(colors[1]))
                p.fillPath(wave,face)
            p.restore()
            p.setBrush(QColor('#202127'))
            p.drawRoundedRect(-11,-105,22,7,2,2)
            p.setPen(Qt.white)
            font=QFont(self.font())
            font.setPixelSize(36 if len(role)<2 else 22)
            font.setWeight(QFont.DemiBold)
            p.setFont(font)
            p.drawText(QRectF(-65,-85,130,62),Qt.AlignCenter,role)
            p.setPen(Qt.NoPen)
            metal=QLinearGradient(0,-4,0,4)
            for stop,col in [(0,'#e5e7ed'),(.3,'#fcfcfe'),(.55,'#bfc3cc'),(1,'#7d818b')]:
                metal.setColorAt(stop,QColor(col))
            p.setBrush(metal)
            p.drawRoundedRect(-97,-4,194,8,4,4)
            p.setBrush(QColor('#a6a9b2'))
            p.drawRoundedRect(-16,-4,32,3,1,1)
            p.restore()
        p.end()


class Monitor(QWidget):
    def __init__(self,view,width,height):
        super().__init__()
        self.view=view
        self.source=width,height
        self.image=None
        self.setMinimumSize(450,254)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(33)

    def refresh(self):
        if not self.isVisible():
            return
        pixels=self.view.frame()
        if pixels:
            w,h=self.source
            self.image=QImage(pixels,w,h,w*3,QImage.Format_RGB888).copy()
            self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        p.fillRect(self.rect(),Qt.black)
        if self.image is not None:
            p.setRenderHint(QPainter.SmoothPixmapTransform)
            size=self.image.size().scaled(self.size(),Qt.KeepAspectRatio)
            p.drawImage(QRectF((self.width()-size.width())/2,(self.height()-size.height())/2,
                               size.width(),size.height()),self.image)
        p.end()
