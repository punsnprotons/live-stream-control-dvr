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

STYLE = """
QWidget { background:#101720; color:#f2f6fa; font-size:15px; }
QLabel { background:transparent; }
QLabel#title { font-size:23px; font-weight:700; }
QLabel#heading { font-size:20px; font-weight:650; }
QLabel#note { font-size:14px; color:#acbed0; }
QLabel#eyebrow { font-size:12px; font-weight:bold; color:#92a9bf; letter-spacing:1px; }
QLabel#mint { color:#68e6c2; font-weight:600; }
QLabel#warning { color:#ffce84; font-size:14px; }
QLabel#clock { font-size:56px; font-weight:600; }
QLabel#code { font-size:19px; font-weight:bold; color:#70eac8; }
QFrame#panel { background:#192432; border:1px solid #2b3a4c; border-radius:16px; }
QLabel#badge { background:#2a394d; border-radius:9px; font-weight:700; color:#bef1e7; }
QPushButton, QComboBox, QSpinBox, QLineEdit { border:1px solid #42556b; padding:10px 13px; border-radius:8px; background:#111c29; min-height:20px; }
QComboBox QAbstractItemView { background:#1e2a39; selection-background-color:#305676; }
QPushButton { font-weight:600; background:#26384b; }
QPushButton:hover { background:#344e66; }
QPushButton:checked, QPushButton#primary { color:#082e29; background:#61e3bc; border:1px solid #61e3bc; }
QPushButton#primary:hover { background:#92f3d4; }
QPushButton:disabled, QPushButton#primary:disabled { color:#8ca0b7; background:#253345; border-color:#34465b; }
QPushButton#stop { color:#ffc7bc; background:#492f38; border-color:#92565b; }
QLineEdit:focus, QSpinBox:focus { border-color:#61e3bc; }
QProgressBar { border:0; background:#334358; border-radius:5px; }
QProgressBar::chunk { background:#61e3bc; border-radius:5px; }
"""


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


def panel(container):
    box=QFrame()
    box.setObjectName('panel')
    layout=QVBoxLayout(box)
    layout.setSpacing(13)
    layout.setContentsMargins(24,22,24,22)
    container.addWidget(box,1)
    return layout


def clock(seconds):
    mins,secs=divmod(max(0,int(seconds)),60)
    return f'{mins:02}:{secs:02}'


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
        self.setWindowTitle('Live Stream Control')
        self.resize(990,685)
        self.setStyleSheet(STYLE)
        base=QVBoxLayout(self)
        base.setContentsMargins(32,25,32,23)
        base.setSpacing(19)
        icon=label('')
        icon.setPixmap(logo().scaled(44,44,Qt.KeepAspectRatio,Qt.SmoothTransformation))
        self.adapter=QComboBox()
        self.adapter.setMinimumWidth(210)
        self.adapter.activated.connect(self.attach)
        line(base,icon,label('Live Stream Control','title'),None,label('ETHERNET','eyebrow'),self.adapter)
        cards=QHBoxLayout()
        cards.setSpacing(18)
        base.addLayout(cards,1)
        left=panel(cards)
        right=panel(cards)
        left.addWidget(label('01    WIRED NETWORK','eyebrow'))
        left.addWidget(label('Pair three laptops','heading'))
        self.host=button('Host on A',lambda:self.choose(True))
        self.join=button('Join as backup',lambda:self.choose(False))
        for b in [self.host,self.join]:
            b.setCheckable(True)
        self.join.setChecked(True)
        line(left,self.host,self.join)
        self.rows=[]
        for role in 'ABC':
            badge=label(role,'badge')
            badge.setFixedSize(36,36)
            badge.setAlignment(Qt.AlignCenter)
            name=label('Primary' if role=='A' else 'Backup')
            status=label('Waiting','note')
            line(left,badge,name,None,status)
            self.rows.append((name,status))
        left.addStretch()
        self.code=label('','code')
        self.tip=label('','note',True)
        self.tip.setMinimumHeight(62)
        self.pair=button('Trust these laptops',self.trust,'primary')
        self.reset=button('Forget group',self.forget)
        for w in [self.code,self.tip,self.pair,self.reset]:
            left.addWidget(w)
        right.addWidget(label('02    PLAYBACK','eyebrow'))
        self.heading=label('Waiting for A','heading')
        right.addWidget(self.heading)
        self.link=QLineEdit()
        self.link.setPlaceholderText('Paste a YouTube Live link')
        self.link.setClearButtonEnabled(True)
        self.link.textChanged.connect(self.sync)
        right.addWidget(self.link)
        self.quality=QComboBox()
        self.quality.addItems(['1080p','720p'])
        self.delay=QSpinBox()
        self.delay.setRange(5,30)
        self.delay.setSuffix(' min')
        self.delay.setValue(30)
        line(right,label('Delay','note'),self.delay,None,self.quality)
        right.addStretch()
        self.reserve=label('PLAYBACK RESERVE','eyebrow')
        self.clock=label('00:00','clock')
        self.bar=QProgressBar()
        self.bar.setFixedHeight(10)
        self.bar.setTextVisible(False)
        self.status=label('','note',True)
        self.status.setMinimumHeight(58)
        self.start=button('Start all three muted',self.begin,'primary')
        self.stop=button('Stop session',self.halt,'stop')
        for w in [self.reserve,self.clock,self.bar,self.status,self.start,self.stop]:
            right.addWidget(w)
        self.footer=label('','note',True)
        base.addWidget(self.footer)
        self.scan()
        self.poll=QTimer(self)
        self.poll.timeout.connect(self.sync)
        self.poll.start(400)
        self.rescan=QTimer(self)
        self.rescan.timeout.connect(self.scan)
        self.rescan.start(2500)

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
            self.room.start(self.link.text(),self.delay.value(),self.quality.currentText())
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
        self.host.setEnabled(not paired)
        self.join.setEnabled(not paired)
        self.candidate=mesh.proposed() if mesh and not paired else {}
        group=mesh.roster if paired else self.candidate
        self.code.setText(comparison(group) if group else '')
        self.code.setVisible(bool(group))
        self.pair.setVisible(not paired)
        self.pair.setEnabled(bool(self.candidate))
        self.reset.setVisible(paired)
        self.reset.setEnabled(not active)
        peers=r.peers if r else {}
        state=r.state if r else {}
        output=state.get('native_output',{})
        for role,(name,status) in zip('ABC',self.rows):
            local=(group.get(role)==mesh.me if group else host and role=='A')
            name.setText(('Primary' if role=='A' else 'Backup')+('  ·  You' if local else ''))
            remote=peers.get(role)
            if local:
                msg='This laptop'
            elif paired:
                msg=('Connected' if not remote['running'] else clock(remote['reserve'])+' ready') if remote else 'Offline'
            else:
                msg='Found' if group else 'Waiting'
            status.setText(msg)
            status.setStyleSheet('color:'+('#62e3bc' if remote or local or group and not paired else '#a8b9ca'))
        count=len(mesh.directory) if mesh else 0
        tip='Select Host on one laptop. Leave the other two on Join as backup.'
        if not mesh:
            tip=self.problem or ('Select the adapter connected to the switch.' if self.options else
                'Connect all three laptops to the same Ethernet switch. Keep each internet connection on Wi-Fi.')
        elif mesh.error or mesh.ip not in self.options:
            tip=mesh.error or 'Ethernet disconnected. Check the cable. Keep the receiver running.'
        elif paired:
            tip=f'{len(peers)} of 2 peers connected. '+('Group saved for next time.' if len(peers)==2 else 'Open the app and confirm trust on both peers.')
        elif group:
            tip='Compare this code on all three screens. If it matches, click Trust on each laptop once.'
        elif count!=2:
            tip=f'Found {count} of 2 other laptops. '+('Check the switch and network permissions.' if count<2 else 'Isolate these three laptops on the switch.')
        self.tip.setText(tip)
        self.link.setVisible(host)
        editing=host and not active
        for w in (self.link,self.delay,self.quality):
            w.setEnabled(editing)
        if not host and r and r.config:
            self.delay.setValue(r.config['target']//60)
            self.quality.setCurrentText(r.config['quality'])
        self.start.setVisible(host and not active)
        self.start.setEnabled(bool(paired and len(peers)==2 and self.link.text().strip()))
        self.stop.setVisible(active)
        self.stop.setText('Stop all receivers' if host else 'Stop this backup')
        self.reserve.setText('PLAYBACK RESERVE   /   '+str(self.delay.value())+' MIN TARGET')
        seconds=output.get('remaining',0)
        self.clock.setText(clock(seconds))
        self.bar.setRange(0,self.delay.value()*60)
        self.bar.setValue(int(seconds))
        title='Start a broadcast' if host else 'Waiting for A'
        msg='Paste the link here once. All three players start muted.' if host else 'The link, quality and delay will arrive automatically from the primary laptop.'
        if active:
            title='Connecting'
            msg=r.notice
            if state:
                title='Paused' if output.get('paused') else 'Playing' if output.get('seconds',0)>0 else 'Filling reserve'
                msg=('Muted' if output.get('muted') else 'Sound on')+'   ·   '+str(len(state['matched_peers']))+'/2 matched   ·   '+str(state['dvr']['retrieved'])+' recovered'
                if state.get('issue'):
                    msg+='\n'+state['issue']
                if output.get('paused'):
                    msg='Waiting for verified media. Playback will resume automatically if it returns.'
        elif r and r.notice:
            msg=r.notice
        self.heading.setText(title)
        self.status.setText(msg)
        self.footer.setText('Player shortcuts     M   Sound on / off        F   Fullscreen        •        Route only A to the hall. Keep all three apps open.')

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
