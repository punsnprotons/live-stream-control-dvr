"""Local control window. The receiver runs on worker threads, with a separate SDL player."""
import ipaddress
import os
from pathlib import Path
import sys

import certifi
from PySide6.QtCore import QLockFile, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPixmap
from PySide6.QtNetwork import QNetworkInterface as NI
from PySide6.QtWidgets import (QApplication, QComboBox, QFrame, QHBoxLayout, QLabel, QLineEdit,
                                QMessageBox, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget)
from mesh import comparison
from receiver import Room

def logo():
    pix=QPixmap(256,256)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#173b42'))
    p.drawRoundedRect(5,5,246,246,56,56)
    for i,h in enumerate([64,116,174,100,56]):
        p.setBrush(QColor('#70f4c9' if i<3 else '#99cfff'))
        p.drawRoundedRect(40+37*i,(256-h)//2,26,h,13,13)
    p.end()
    return pix


def adapters():
    # List only active wired IPv4 interfaces. A link-local address on a switch is fine.
    items={}
    for nic in NI.allInterfaces():
        if nic.type()!=NI.InterfaceType.Ethernet or not nic.flags() & NI.IsRunning:
            continue
        for addr in nic.addressEntries():
            ip=addr.ip().toString()
            if ':' in ip or not 1<=addr.prefixLength()<=30:
                continue
            value=ipaddress.ip_address(ip)
            if value.is_loopback or value.is_unspecified:
                continue
            items[ip]=(addr.prefixLength(),nic.humanReadableName())
    return items


def label(text,kind='',wrap=False):
    view=QLabel(text)
    view.setTextFormat(Qt.PlainText)
    view.setObjectName(kind)
    view.setWordWrap(wrap)
    return view


def button(text,fn,kind=''):
    b=QPushButton(text)
    b.setObjectName(kind)
    b.clicked.connect(fn)
    return b


def line(container,*children):
    row=QHBoxLayout()
    row.setSpacing(10)
    for child in children:
        if child is None:
            row.addStretch()
        else:
            row.addWidget(child)
    container.addLayout(row)
    return row


def clock(seconds):
    mins,secs=divmod(max(0,int(seconds)),60)
    return f'{mins:02}:{secs:02}'


from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QImage, QLinearGradient, QPen, QPolygonF, QFont
from PySide6.QtWidgets import QSizePolicy
from video_link import VideoLink, WIDTH, HEIGHT, MUTE, SHOW, FULL

STYLE = """
QWidget {color:#17283e; font-size:15px;}
QWidget#window {background:#f3f6f9;}
QLabel {background:transparent;}
QLabel#title {font-size:22px; font-weight:700;}
QLabel#heading {font-size:18px; font-weight:650;}
QLabel#note {color:#53657a; font-size:14px;}
QLabel#eyebrow {font-size:12px; color:#596d82; font-weight:650; letter-spacing:1px;}
QLabel#state {background:#d8f3ea; color:#116452; border-radius:12px; padding:6px 12px; font-weight:600; font-size:13px;}
QLabel#code {font-size:20px; color:#126555; font-weight:bold;}
QLabel#clock {font-size:25px; font-weight:650;}
QLabel#badge {background:#eaf0f5; color:#36506f; font-weight:700; border-radius:10px;}
QFrame#panel {background:white; border:1px solid #dce4ed; border-radius:15px;}
QFrame#tools {background:#142336; border-bottom-left-radius:12px; border-bottom-right-radius:12px;}
QFrame#rule {background:#e3e9ef;}
QPushButton, QComboBox, QSpinBox, QLineEdit {background:white; border:1px solid #cbd6e2; border-radius:8px; padding:9px 12px; min-height:20px;}
QLineEdit:focus, QSpinBox:focus {border:1px solid #008669;}
QLineEdit:disabled,QComboBox:disabled,QSpinBox:disabled {background:#f3f6f9;color:#526679;}
QComboBox QAbstractItemView {background:white;color:#1a2b42;selection-color:white;selection-background-color:#127a69;}
QPushButton {font-weight:600; font-size:14px;}
QPushButton:hover {background:#eef3f7;}
QPushButton:checked {background:#dff5ee; border-color:#66bcaa; color:#105c4b;}
QPushButton#primary {background:#00795f;color:white;border:none;min-height:25px;font-size:15px;}
QPushButton#primary:hover {background:#06654f;}
QPushButton#primary:disabled {color:#607486; background:#e5ebf1;}
QPushButton#stop {background:#fdeae8;border-color:#f3d1cb;color:#9b3429;}
QPushButton#reset {color:#586c83; border:none; padding:4px 7px;}
QPushButton#media {background:transparent;color:#f6fbff;border:none;padding:6px 9px;}
QPushButton#media:hover {background:#26405b;}
QPushButton#media:disabled {color:#8494a8;}
QProgressBar {border:none;background:#e5ebf2;border-radius:4px;}
QProgressBar::chunk {background:#0b9679;border-radius:4px;}
"""

def glyph(name, color='#c9dae9'):
    img=QPixmap(44,44)
    img.fill(Qt.transparent)
    q=QPainter(img)
    q.setRenderHint(QPainter.Antialiasing)
    q.scale(2,2)
    q.setPen(QPen(QColor(color),1.7,Qt.SolidLine,Qt.RoundCap,Qt.RoundJoin))
    if name in ('sound','mute'):
        q.drawPolygon(QPolygonF([QPointF(x,y) for x,y in ((2,8),(6,8),(11,4),(11,18),(6,14),(2,14))]))
        if name=='sound':
            for w in (5,9):
                q.drawArc(9-w,11-w,w*2,w*2,-40*16,80*16)
        else:
            q.drawLine(15,9,20,14)
            q.drawLine(15,14,20,9)
    elif name=='pop':
        q.drawRoundedRect(2,5,15,14,2,2)
        q.fillRect(9,2,12,10,QColor('#142336'))
        q.drawLine(11,11,19,3)
        q.drawLine(13,3,19,3)
        q.drawLine(19,3,19,9)
    else:
        for x,y,i,j in ((3,3,5,5),(19,3,-5,5),(3,19,5,-5),(19,19,-5,-5)):
            q.drawLine(x,y,x+i,y)
            q.drawLine(x,y,x,y+j)
    q.end()
    return QIcon(img)


class Monitor(QWidget):
    def __init__(self,view):
        super().__init__()
        self.view=view
        self.image=None
        self.detail=''
        self.caption='Video plays here'
        self.setMinimumSize(448,252)
        self.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Expanding)
        self.timer=QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(33)

    def refresh(self):
        if not self.isVisible():
            return
        pixels=self.view.frame()
        if pixels:
            self.image=QImage(pixels,WIDTH,HEIGHT,WIDTH*3,QImage.Format_RGB888).copy()
            self.update()

    def paintEvent(self,event):
        p=QPainter(self)
        w,h=self.width(),self.height()
        p.setRenderHint(QPainter.Antialiasing)
        if self.image is not None:
            p.fillRect(self.rect(),Qt.black)
            size=self.image.size().scaled(self.size(),Qt.KeepAspectRatio)
            p.drawImage(QRectF((w-size.width())/2,(h-size.height())/2,size.width(),size.height()),self.image)
        else:
            bg=QLinearGradient(0,0,w,h)
            bg.setColorAt(0,QColor('#132338'))
            bg.setColorAt(.55,QColor('#142d40'))
            bg.setColorAt(1,QColor('#104243'))
            p.setPen(Qt.NoPen)
            p.setBrush(bg)
            p.drawRoundedRect(0,0,w,h+14,12,12)
            p.setPen(QPen(QColor(157,204,215,24),1))
            for i in range(-8,9):
                p.drawEllipse(QPointF(w*.91,h*1.5),w*.56+i*17,w*.56+i*17)
            p.translate(w/2,h/2-32)
            p.setBrush(QColor('#66e4c1'))
            p.setPen(Qt.NoPen)
            p.drawEllipse(QPointF(0,0),27,27)
            p.setBrush(QColor('#12363d'))
            p.drawPolygon(QPolygonF([QPointF(-6,-10),QPointF(10,0),QPointF(-6,10)]))
            for text,y,size,col in [(self.caption,41,21,'#ffffff'),(self.detail,72,14,'#bfd4e1')]:
                f=QFont(self.font())
                f.setPixelSize(size)
                f.setBold(size>15)
                p.setFont(f)
                p.setPen(QColor(col))
                p.drawText(QRectF(-w/2,y,w,25),Qt.AlignCenter,text)
        p.end()


def panel(row,weight):
    box=QFrame()
    box.setObjectName('panel')
    stack=QVBoxLayout(box)
    stack.setSpacing(13)
    stack.setContentsMargins(20,20,20,20)
    row.addWidget(box,weight)
    return stack


def rule(stack):
    sep=QFrame()
    sep.setObjectName('rule')
    sep.setFixedHeight(1)
    stack.addWidget(sep)


class Window(QWidget):
    def __init__(self,root, *, interfaces=adapters, factory=Room):
        super().__init__()
        self.root=root
        self.interfaces=interfaces
        self.factory=factory
        self.room=None
        self.options={}
        self.candidate={}
        self.problem=''
        self.silent=False
        self.view=VideoLink()
        self.setWindowTitle('Live Stream Control')
        self.resize(1100,698)
        self.setObjectName('window')
        self.setStyleSheet(STYLE)
        self.icons={k:glyph(k, '#7cebc8' if k=='sound' else '#d2deec') for k in ['sound','mute','full','pop']}
        base=QVBoxLayout(self)
        base.setContentsMargins(24,19,24,21)
        base.setSpacing(16)
        icon=label('')
        icon.setPixmap(logo().scaled(40,40,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.adapter=QComboBox()
        self.adapter.setMinimumWidth(205)
        self.adapter.activated.connect(self.attach)
        line(base,icon,label('Live Stream Control','title'),None,label('Ethernet','note'),self.adapter)
        cards=QHBoxLayout()
        cards.setSpacing(16)
        base.addLayout(cards,1)
        left=panel(cards,2)
        right=panel(cards,1)
        right.parentWidget().setMinimumWidth(334)
        right.parentWidget().setMaximumWidth(390)
        self.heading=label('Standby','state')
        line(left,label('Local player','heading'),None,self.heading)
        self.monitor=Monitor(self.view)
        video=QVBoxLayout()
        video.setSpacing(0)
        video.addWidget(self.monitor,1)
        tools=QFrame()
        tools.setObjectName('tools')
        toolrow=QVBoxLayout(tools)
        toolrow.setContentsMargins(6,6,6,6)
        self.sound=button('Sound on',self.toggle,'media')
        self.showvideo=button('Open video window',lambda:self.view.command(SHOW),'media')
        self.showvideo.setIcon(self.icons['pop'])
        self.full=button('Fullscreen',lambda:self.view.command(FULL),'media')
        self.full.setIcon(self.icons['full'])
        line(toolrow,self.sound,None,self.showvideo,self.full)
        video.addWidget(tools)
        left.addLayout(video,1)
        self.clock=label('00:00','clock')
        self.reserve=label('Playback reserve','note')
        self.target=label('','note')
        line(left,self.clock,self.reserve,None,self.target)
        self.bar=QProgressBar()
        self.bar.setFixedHeight(8)
        self.bar.setTextVisible(False)
        left.addWidget(self.bar)
        self.status=label('','note',True)
        self.status.setMinimumHeight(42)
        left.addWidget(self.status)
        self.reset=button('Forget group',self.forget,'reset')
        line(right,label('Laptops','heading'),None,self.reset)
        self.host=button('Host on A',lambda:self.choose(True))
        self.join=button('Join as backup',lambda:self.choose(False))
        for b in (self.host,self.join):
            b.setCheckable(True)
        self.join.setChecked(True)
        line(right,self.host,self.join)
        self.rows=[]
        for role in 'ABC':
            badge=label(role,'badge')
            badge.setFixedSize(33,33)
            badge.setAlignment(Qt.AlignCenter)
            name=label('')
            status=label('Waiting','note')
            line(right,badge,name,None,status)
            self.rows.append((name,status))
        self.code=label('','code')
        self.tip=label('','note',True)
        self.pair=button('Trust these laptops',self.trust,'primary')
        for w in (self.code,self.tip,self.pair):
            right.addWidget(w)
        right.addStretch()
        rule(right)
        self.setup=label('Broadcast','heading')
        self.link=QLineEdit()
        self.link.setPlaceholderText('Paste YouTube Live link')
        self.link.setClearButtonEnabled(True)
        self.link.textChanged.connect(self.sync)
        self.setupNote=label('','note',True)
        for w in (self.setup,self.link,self.setupNote):
            right.addWidget(w)
        self.quality=QComboBox()
        self.quality.addItems(['1080p','720p'])
        self.delay=QSpinBox()
        self.delay.setRange(5,30)
        self.delay.setSuffix(' min')
        self.delay.setValue(30)
        self.delay.valueChanged.connect(self.sync)
        line(right,label('Delay','note'),self.delay,None,self.quality)
        self.start=button('Start playback',self.begin,'primary')
        self.stop=button('Stop session',self.halt,'stop')
        right.addWidget(self.start)
        right.addWidget(self.stop)
        self.scan()
        self.poll=QTimer(self)
        self.poll.timeout.connect(self.sync)
        self.poll.start(300)
        self.rescan=QTimer(self)
        self.rescan.timeout.connect(self.scan)
        self.rescan.start(2500)

    def toggle(self):
        if self.room and self.room.job:
            self.view.command(MUTE)
        else:
            self.silent=not self.silent
            self.sync()

    def scan(self):
        items=self.interfaces()
        active=self.room and self.room.job
        if items!=self.options or not self.adapter.count():
            old=self.adapter.currentData()
            self.adapter.clear()
            self.options=items
            if not items:
                self.adapter.addItem('Waiting for cable')
            elif len(items)>1:
                self.adapter.addItem('Select wired adapter')
            for ip,(_,name) in items.items():
                self.adapter.addItem(name+'  ·  '+ip,ip)
            if old in items:
                self.adapter.setCurrentIndex(self.adapter.findData(old))
        if not active:
            self.attach()
        self.sync()

    def attach(self):
        ip=self.adapter.currentData()
        if self.room and (self.room.mesh.ip==ip or self.room.job):
            return
        if self.room:
            self.room.close()
            self.room=None
        self.problem=''
        if ip:
            try:
                self.room=self.factory(self.root,ip,self.options[ip][0])
                self.room.monitor=self.view
                if not self.room.mesh.roster:
                    self.room.mesh.hosting=self.host.isChecked()
            except (OSError,ValueError) as err:
                self.problem='Cannot open the wired connection. Check local network access and port 48542.'
        self.sync()

    def choose(self,hosting):
        self.host.setChecked(hosting)
        if self.room and not self.room.mesh.roster:
            self.room.mesh.hosting=hosting
        self.sync()

    def trust(self):
        try:
            self.room.mesh.pair(self.candidate)
        except (OSError,ValueError):
            QMessageBox.warning(self,'Pairing changed','Check that all three laptops still show the same code.')
        self.sync()

    def forget(self):
        if QMessageBox.question(self,'Forget group','Remove saved trust on this laptop?')==QMessageBox.Yes:
            self.room.mesh.forget()
            self.room.peers={}
            self.link.clear()
            self.sync()

    def begin(self):
        try:
            self.room.start(self.link.text(),self.delay.value(),self.quality.currentText(),silent=self.silent)
            self.silent=False
        except ValueError as err:
            QMessageBox.warning(self,'Cannot start',str(err))
        self.sync()

    def halt(self):
        detail='Stop all three receivers and discard their reserves?' if self.room.mesh.role=='A' else 'Stop this backup and discard its reserve?'
        if QMessageBox.question(self,'Stop playback',detail)==QMessageBox.Yes:
            self.room.stop()

    def sync(self,*_):
        r=self.room
        mesh=r.mesh if r else None
        paired=bool(mesh and mesh.roster)
        host=mesh.hosting if mesh else self.host.isChecked()
        active=bool(r and r.job)
        self.adapter.setEnabled(not active)
        self.host.setChecked(host)
        self.join.setChecked(not host)
        self.host.setVisible(not paired)
        self.join.setVisible(not paired)
        self.candidate=mesh.proposed() if mesh and not paired else {}
        group=mesh.roster if paired else self.candidate
        self.code.setText(comparison(group) if group else '')
        self.code.setVisible(bool(self.candidate))
        self.pair.setVisible(bool(self.candidate))
        self.pair.setEnabled(bool(self.candidate))
        self.reset.setVisible(paired and not active)
        peers=r.peers if r else {}
        state=r.state if r else {}
        output=state.get('native_output',{})
        playing=bool(output.get('seconds'))
        prepared=active and bool(output)
        muted=output.get('muted',not host or (r.start_silent if active else self.silent))
        for role,(name,status) in zip('ABC',self.rows):
            local=(group.get(role)==mesh.me if group else host and role=='A')
            name.setText(('Primary' if role=='A' else 'Backup')+('  ·  You' if local else ''))
            remote=peers.get(role)
            if local:
                msg='Muted' if muted else 'Sound on'
            elif paired:
                msg=('Connected' if not remote['running'] else clock(remote['reserve'])+('  ·  Muted' if remote.get('muted') else '  ·  Sound on')) if remote else 'Offline'
            else:
                msg='Found' if group else 'Waiting'
            status.setText(msg)
            status.setStyleSheet('color:'+('#00765f' if remote or local or group and not paired else '#627489'))
        count=len(mesh.directory) if mesh else 0
        tip='Choose Host on one laptop. Leave the others on Join as backup.'
        if not mesh:
            tip=self.problem or ('Select the adapter connected to the switch.' if self.options else
                'Connect all three laptops to the same Ethernet switch. Keep Wi-Fi on for internet.')
        elif mesh.error or mesh.ip not in self.options:
            tip=mesh.error or 'Ethernet disconnected. Check the cable and keep the receiver running.'
        elif paired:
            tip='All three laptops connected.' if len(peers)==2 else 'Waiting for both trusted laptops to connect.'
        elif group:
            tip='Check that this code matches on every screen, then trust the group on each laptop.'
        elif count!=2:
            tip=f'Found {count} of 2 other laptops. '+('Check the switch and local network access.' if count<2 else 'Use a private three-laptop switch.')
        self.tip.setText(tip)
        self.link.setVisible(host and not active)
        self.setup.setText('Broadcast' if host else 'Backup playback')
        self.setupNote.setText(('Audio from A only. Both backups start muted.' if not muted else 'Silent start selected. All laptops start muted.')
                               if host and not active else 'This laptop uses its system audio output.' if host else
                               'The link and settings come from A. This laptop starts muted.')
        for w in (self.link,self.delay,self.quality):
            w.setEnabled(host and not active)
        if not host and r and r.config:
            self.delay.setValue(r.config['target']//60)
            self.quality.setCurrentText(r.config['quality'])
        self.start.setVisible(host and not active)
        self.start.setEnabled(bool(paired and len(peers)==2 and self.link.text().strip()))
        self.stop.setVisible(active)
        self.stop.setText('Stop all receivers' if host else 'Stop this backup')
        self.sound.setText('Unmute' if muted else 'Sound on')
        self.sound.setIcon(self.icons['mute' if muted else 'sound'])
        self.sound.setEnabled(prepared or host and not active)
        self.sound.setToolTip('Turn sound on' if muted else 'Mute this laptop')
        if not host and not prepared:
            self.sound.setText('Muted')
        for b in [self.showvideo,self.full]:
            b.setEnabled(prepared)
        seconds=output.get('remaining',0)
        goal=self.delay.value()*60
        self.clock.setText(clock(seconds))
        self.target.setText('Target   '+clock(goal))
        self.bar.setRange(0,goal)
        self.bar.setValue(int(seconds))
        title='Standby'
        caption='Video plays here'
        detail='This laptop  /  System audio' if host and not muted else 'This laptop  /  Muted'
        msg='For the hall, open the video window while buffering. Move it to the HDMI display and press F.'
        if not host:
            title='Backup'
            msg='Only route one laptop to the hall. Check the playback position before switching to a backup.'
        if active:
            title='Connecting'
            caption='Waiting for live video'
            detail='Checking the YouTube feed'
            msg=r.notice
            if state:
                title='Paused' if output.get('paused') else 'Playing' if playing else 'Buffering'
                caption='Building your reserve'
                detail='About '+clock(goal-seconds)+' until playback' if seconds<goal else 'Checking both backups'
                if playing:
                    msg='Open video window to send a clean picture to the hall. Move it to the HDMI display and press F.'
                else:
                    msg='Video starts here once all three match and the reserve is full. You can open the hall window now.'
                if state.get('issue'):
                    msg=state['issue']
                if output.get('paused'):
                    msg='Waiting for verified media. Playback resumes automatically if recovery succeeds.'
                if self.view.data[5]:
                    msg='Preview unavailable. Open the video window to see the full picture.'
        elif r and r.notice:
            msg=r.notice
        if not active:
            if self.monitor.image is not None:
                self.monitor.image=None
                self.view.clear()
        self.monitor.caption=caption
        self.monitor.detail=detail
        self.monitor.update()
        self.heading.setText(title)
        self.status.setText(msg)

    def closeEvent(self,event):
        if self.room:
            if self.room.job and QMessageBox.question(self,'Close receiver','Closing this laptop’s receiver discards its playback reserve. Continue?')!=QMessageBox.Yes:
                event.ignore()
                return
            self.room.close()
        event.accept()


def main():
    media = Path(__file__).resolve().parents[2]/'media'
    if (media / ('ffmpeg.exe' if sys.platform=='win32' else 'ffmpeg')).is_file():
        os.environ['LSC_MEDIA']=str(media)
        for key in ('PYTHONHOME','PYTHONPATH','QT_PLUGIN_PATH'):
            os.environ.pop(key,None)
        os.environ['PYTHONNOUSERSITE']='1'
        os.environ['PYTHONDONTWRITEBYTECODE']='1'
    os.environ.setdefault('SSL_CERT_FILE',certifi.where())
    app=QApplication(sys.argv)
    app.setApplicationName('Live Stream Control')
    app.setWindowIcon(QIcon(logo()))
    app.setStyle('Fusion')
    root=Path(QStandardPaths.writableLocation(QStandardPaths.AppLocalDataLocation))
    root.mkdir(exist_ok=True,parents=True)
    lock=QLockFile(str(root/'app.lock'))
    if not lock.tryLock(0):
        QMessageBox.information(None,'Live Stream Control','This receiver is already open.')
        return 1
    window=Window(root)
    window.show()
    return app.exec()


if __name__=='__main__':
    sys.exit(main())
