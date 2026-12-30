"""Local control window. The receiver runs on worker threads, with a separate SDL player."""
import ipaddress
import os
from pathlib import Path
import sys
import time

import certifi
from PySide6.QtCore import QEvent, QSize, QLockFile, QStandardPaths, Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QLinearGradient, QPainter, QPalette, QPixmap
from PySide6.QtNetwork import QNetworkInterface as NI
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QLineEdit,
                                QMessageBox, QProgressBar, QPushButton, QSpinBox, QVBoxLayout, QWidget)
from player_ui import Laptops, Monitor, Selector, STYLE, glyph
from mesh import comparison
from receiver import Room
from venue import command
from video_link import VideoLink, WIDTH, HEIGHT, MUTE, SHOW, FULL


def logo():
    pix=QPixmap(1024,1024)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    bg=QLinearGradient(512,100,512,925)
    bg.setColorAt(0,QColor('#41bcff'))
    bg.setColorAt(.65,QColor('#0577f7'))
    bg.setColorAt(1,QColor('#0753d2'))
    p.setBrush(bg)
    p.setPen(Qt.NoPen)
    p.drawRoundedRect(100,100,824,824,186,186)
    p.drawPixmap(186,186,glyph('brand','#ffffff',652).pixmap(652,652))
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
    b.setCursor(Qt.PointingHandCursor)
    b.setAutoDefault(False)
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


class Window(QWidget):
    def __init__(self,root, *, interfaces=adapters, factory=Room):
        super().__init__()
        self.root=root
        self.interfaces=interfaces
        self.factory=factory
        self.room=None
        self.solo=False
        self.options={}
        self.candidate={}
        self.problem=''
        self.silent=False
        self.view=VideoLink()
        self.setWindowTitle('Live Stream Control')
        self.resize(1000,686)
        self.setObjectName('window')
        palette=self.palette()
        palette.setColor(QPalette.PlaceholderText,QColor('#797b85'))
        palette.setColor(QPalette.Base,QColor('#ffffff'))
        palette.setColor(QPalette.Text,QColor('#1d1d20'))
        self.setPalette(palette)
        self.setStyleSheet(STYLE)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setFocus()
        self.icons={name:glyph(name) for name in ('sound','mute','full','display')}
        base=QVBoxLayout(self)
        base.setContentsMargins(0,0,0,0)
        base.setSpacing(0)
        top=QFrame()
        top.setFixedHeight(58)
        header=QHBoxLayout(top)
        header.setContentsMargins(21,0,15,0)
        header.setSpacing(9)
        icon=label('')
        icon.setPixmap(glyph('brand','#087af5').pixmap(27,27))
        self.heading=label('','note')
        self.network=button('',self.connections,'network')
        self.network.setToolTip('Laptops and Ethernet settings')
        self.settings=button('',self.connections,'plain')
        self.settings.setIcon(glyph('settings'))
        self.settings.setIconSize(QSize(20,20))
        self.settings.setAccessibleName('Connection settings')
        self.stop=button('Stop',self.halt,'stop')
        self.stop.setIcon(glyph('stop','#cf342c'))
        for item in (icon,label('Live Stream Control','brand'),self.heading):
            header.addWidget(item)
        header.addStretch()
        for item in (self.network,self.settings,self.stop):
            header.addWidget(item)
        base.addWidget(top)
        self.details=QDialog(self)
        self.details.setWindowTitle('Connections')
        self.details.setFixedWidth(394)
        details=QVBoxLayout(self.details)
        details.setContentsMargins(24,22,24,22)
        details.setSpacing(15)
        self.reset=button('Forget group',self.forget,'plain')
        line(details,label('Laptops','heading'),None,self.reset)
        self.rows=[]
        self.badges={}
        for role in 'ABC':
            badge=label(role,'badge')
            self.badges[role]=badge
            badge.setFixedSize(32,32)
            badge.setAlignment(Qt.AlignCenter)
            name=label('')
            status=label('Waiting','small')
            line(details,badge,name,None,status)
            self.rows.append((name,status))
        self.adapter=Selector()
        self.adapter.setMaximumWidth(340)
        self.adapter.activated.connect(self.attach)
        self.tip=label('','note',True)
        self.wiredLabel=label('Ethernet','small')
        details.addWidget(self.wiredLabel)
        details.addWidget(self.adapter)
        details.addWidget(self.tip)
        self.wifi=Selector()
        self.wifi.addItem('No automatic Wi-Fi switch',None)
        for nic in NI.allInterfaces():
            if nic.type()!=NI.InterfaceType.Wifi:
                continue
            # macOS also advertises virtual interfaces such as ap1 as Wi-Fi.
            interface=nic.name() if sys.platform=='darwin' else nic.humanReadableName()
            try:
                command('validation',interface)
            except ValueError:
                continue
            self.wifi.addItem(nic.humanReadableName(),interface)
        self.venue=QLineEdit()
        self.venue.setMaxLength(64)
        self.venue.setPlaceholderText('Saved venue Wi-Fi name or profile')
        self.venue.setAccessibleName('Venue Wi-Fi profile')
        self.venue.setMinimumHeight(37)
        self.venue.setEnabled(False)
        self.wifi.currentIndexChanged.connect(lambda *_:self.venue.setEnabled(bool(self.wifi.currentData())))
        self.wifiNote=label('Optional. Test and save the venue network in system settings first. Enter its name only, never its password.','small',True)
        details.addWidget(label('Automatic Wi-Fi backup','heading'))
        details.addWidget(self.wifi)
        details.addWidget(self.venue)
        details.addWidget(self.wifiNote)
        self.savedVenue=None
        self.done=button('Done',self.apply_connections)
        line(details,None,self.done)
        self.page=QWidget()
        align=QVBoxLayout(self.page)
        align.setContentsMargins(0,0,0,18)
        self.form=QWidget()
        self.form.setFixedWidth(526)
        form=QVBoxLayout(self.form)
        form.setContentsMargins(2,2,2,2)
        form.setSpacing(16)
        self.art=Laptops()
        form.addWidget(self.art,0,Qt.AlignHCenter)
        self.title=label('','title')
        self.subtitle=label('','note',True)
        self.code=label('','code')
        self.remaining=label('','title')
        for item in (self.title,self.subtitle,self.remaining,self.code):
            item.setAlignment(Qt.AlignCenter)
            form.addWidget(item)
        self.roles=QFrame()
        self.roles.setObjectName('switch')
        roles=QHBoxLayout(self.roles)
        roles.setContentsMargins(4,4,4,4)
        roles.setSpacing(1)
        self.host=button('Host on A',lambda:self.choose(True),'role')
        self.join=button('Join as backup',lambda:self.choose(False),'role')
        for b in (self.host,self.join):
            b.setCheckable(True)
            roles.addWidget(b,1)
        self.join.setChecked(True)
        form.addWidget(self.roles)
        self.pair=button('Trust these laptops',self.trust,'primary')
        self.selectAdapter=button('Choose Ethernet adapter',self.connections,'primary')
        form.addWidget(self.pair)
        form.addWidget(self.selectAdapter)
        self.entry=QFrame()
        self.entry.setObjectName('entry')
        self.entry.setFixedHeight(54)
        url=QHBoxLayout(self.entry)
        url.setContentsMargins(15,0,9,0)
        url.setSpacing(10)
        yt=label('')
        yt.setPixmap(glyph('youtube','#ff0033').pixmap(25,25))
        self.link=QLineEdit()
        self.link.setAccessibleName('YouTube Live link')
        self.link.setPlaceholderText('Paste a YouTube Live link')
        self.link.setClearButtonEnabled(True)
        self.link.textChanged.connect(self.sync)
        self.link.installEventFilter(self)
        self.paste=button('Paste',lambda:self.link.setText(QApplication.clipboard().text().strip()),'paste')
        url.addWidget(yt)
        url.addWidget(self.link,1)
        url.addWidget(self.paste)
        form.addWidget(self.entry)
        self.optionsRow=QWidget()
        options=QHBoxLayout(self.optionsRow)
        options.setContentsMargins(0,0,0,0)
        options.setSpacing(8)
        self.quality=Selector()
        self.quality.setAccessibleName('Video quality')
        self.quality.addItems(['1080p','720p'])
        self.quality.setFixedWidth(104)
        self.delay=QSpinBox()
        self.delay.setAccessibleName('Playback delay in minutes')
        self.delay.setButtonSymbols(QSpinBox.NoButtons)
        self.delay.setAlignment(Qt.AlignCenter)
        self.delay.setFixedSize(73,38)
        self.delay.setRange(5,30)
        self.delay.setSuffix(' min')
        self.delay.setValue(30)
        self.delay.valueChanged.connect(self.sync)
        self.minus=button('−',self.delay.stepDown,'step')
        self.plus=button('+',self.delay.stepUp,'step')
        for b,t in ((self.minus,'Decrease delay'),(self.plus,'Increase delay')):
            b.setFixedSize(35,38)
            b.setAccessibleName(t)
        for item in (label('Delay','small'),self.minus,self.delay,self.plus):
            options.addWidget(item)
        options.addStretch()
        options.addWidget(self.quality)
        self.sound=button('Sound on',self.toggle,'plain')
        self.sound.setIconSize(QSize(20,20))
        self.initialSound=button('Sound on',self.toggle)
        self.initialSound.setFixedWidth(126)
        options.addWidget(self.initialSound)
        form.addWidget(self.optionsRow)
        self.start=button('Start playback',self.begin,'primary')
        self.start.setIcon(glyph('play','white'))
        self.start.setIconSize(QSize(20,20))
        form.addWidget(self.start)
        self.mode=button('Play on this laptop only',self.switch_mode,'plain')
        form.addWidget(self.mode)
        align.addWidget(self.form,0,Qt.AlignCenter)
        base.addWidget(self.page,1)
        self.monitor=Monitor(self.view,WIDTH,HEIGHT)
        base.addWidget(self.monitor,1)
        self.status=label('','alert',True)
        self.status.setAlignment(Qt.AlignCenter)
        base.addWidget(self.status)
        self.controls=QFrame()
        self.controls.setObjectName('toolbar')
        bar=QHBoxLayout(self.controls)
        bar.setContentsMargins(12,11,12,11)
        bar.setSpacing(13)
        self.clock=label('00:00','clock')
        self.target=label('','small')
        self.bar=QProgressBar()
        self.bar.setFixedHeight(6)
        self.bar.setTextVisible(False)
        self.bar.setAccessibleName('Buffered time in seconds')
        self.showvideo=button('Hall window',lambda:self.view.command(SHOW),'plain')
        self.showvideo.setIcon(self.icons['display'])
        self.showvideo.setToolTip('Open a clean video window, move it to the hall display and press F')
        self.full=button('',lambda:self.view.command(FULL),'plain')
        self.full.setToolTip('Toggle fullscreen in the hall window (F)')
        self.full.setShortcut('F')
        self.full.setAccessibleName('Fullscreen')
        self.full.setIcon(self.icons['full'])
        for b in (self.showvideo,self.full):
            b.setIconSize(QSize(20,20))
        for item in (self.sound,label('Buffer','small'),self.clock,self.bar,self.target,self.showvideo,self.full):
            bar.addWidget(item,1 if item==self.bar else 0)
        base.addWidget(self.controls)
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

    def switch_mode(self):
        if self.room:
            with self.room.lock:
                if self.room.job:
                    return
                if self.room.mesh.role in ('B','C'):
                    self.silent=True
                self.room.close()
            self.room=None
        self.solo=not self.solo
        self.host.setChecked(False)
        self.join.setChecked(True)
        self.link.clear()
        self.attach()

    def attach(self):
        ip=None if self.solo else self.adapter.currentData()
        if self.room and (self.room.mesh.ip==ip or self.room.job):
            return
        if self.room:
            self.room.close()
            self.room=None
        self.problem=''
        if self.solo:
            self.room=Room(self.root)
            self.room.monitor=self.view
            self.room.venue=self.savedVenue
        elif ip:
            try:
                self.room=self.factory(self.root,ip,self.options[ip][0])
                self.room.monitor=self.view
                self.room.venue=self.savedVenue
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
            QMessageBox.warning(self,'Pairing changed','Check that all laptops still show the same code.')
        self.sync()

    def forget(self):
        if QMessageBox.question(self,'Forget group','Remove saved trust on this laptop?')==QMessageBox.Yes:
            self.details.accept()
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
        detail='Stop all paired receivers and discard their reserves?' if self.room.mesh.role=='A' else 'Stop this backup and discard its reserve?'
        if self.solo:
            detail='Stop this laptop and discard its reserve?'
        if QMessageBox.question(self,'Stop playback',detail)==QMessageBox.Yes:
            self.room.stop()

    def sync(self,*_):
        r=self.room
        mesh=r.mesh if r else None
        paired=bool(mesh and mesh.roster)
        host=mesh.hosting if mesh else self.host.isChecked()
        active=bool(r and r.job)
        self.mode.setVisible(not active)
        self.mode.setText('Connect other laptops' if self.solo else 'Play on this laptop only')
        self.wiredLabel.setVisible(not self.solo)
        self.adapter.setVisible(not self.solo)
        self.adapter.setEnabled(not active)
        self.host.setChecked(host)
        self.join.setChecked(not host)
        self.host.setVisible(not paired)
        self.join.setVisible(not paired)
        self.candidate=mesh.proposed() if mesh and not paired else {}
        group=mesh.roster if paired else self.candidate
        total=len(group) if group else 2
        needed=total-1
        self.pair.setText(f'Trust {total} laptops')
        self.wifi.setEnabled(not active)
        if active:
            self.venue.setEnabled(False)
        fb=getattr(r,'fallback',None) if active else None
        self.wifiNote.setText(fb.notice if fb else
            'Disabled for this session.' if active else
            'Save the venue network in system settings first. Use its name only. Done arms this laptop until you quit.')
        self.code.setText(comparison(group) if group else '')
        self.code.setVisible(bool(self.candidate))
        self.pair.setVisible(bool(self.candidate))
        self.pair.setEnabled(bool(self.candidate))
        self.reset.setVisible(paired and not active and not self.solo)
        peers=r.peers if r else {}
        state=r.state if r else {}
        output=state.get('native_output',{})
        playing=bool(output.get('seconds'))
        prepared=active and bool(output)
        muted=output.get('muted',not host or (r.start_silent if active else self.silent))
        for role,(name,status) in zip('ABC',self.rows):
            for widget in (name,status,self.badges[role]):
                widget.setVisible(role in 'ABC'[:total])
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
        tip='Choose Host on A once. Leave backups on Join as backup.'
        if self.solo:
            tip='Automatic DVR recovery is on. Peer sharing is off.'
        elif not mesh:
            tip=self.problem or ('Select the adapter connected to the switch.' if self.options else
                'Connect laptops by Ethernet. Keep Wi-Fi on.')
        elif mesh.error or mesh.ip not in self.options:
            tip=mesh.error or 'Ethernet disconnected. Check the cable and keep the receiver running.'
        elif paired:
            tip='All paired laptops connected.' if len(peers)==needed else 'Playback can start without the other laptops.'
        elif group:
            tip='Check that this code matches on every screen, then trust the group on each laptop.'
        elif count not in (1,2):
            tip=f'Found {count} other laptops. '+('Check the switch and local network access.' if count<1 else 'Use a private switch for two or three laptops.')
        timing=''
        if active and playing and paired and total==2:
            backup=peers.get('B',{})
            delta=getattr(r,'offset',None)
            if host:
                delta=backup.get('offset') if time.monotonic()-backup.get('_sent',0)<1.8 else None
            if type(delta) in (float,int) and abs(delta)<50000:
                direction='ahead' if delta>0 else 'behind'
                timing='B within 0.05 s of A' if abs(delta)<.05 else f'B {abs(delta):.2f} s {direction}'
            else:
                timing='Timing unavailable'
            if len(peers)==needed:
                tip=timing+' · Check on headphones before switching.'
        self.tip.setText(tip)
        self.minus.setEnabled(self.delay.value()>self.delay.minimum())
        self.plus.setEnabled(self.delay.value()<self.delay.maximum())
        self.roles.setVisible(not paired)
        self.entry.setVisible(host and paired and not active)
        self.paste.setVisible(not self.link.text())
        self.optionsRow.setVisible(host and paired and not active)
        self.start.setVisible(host and paired and not active)
        self.start.setEnabled(bool(host and paired and self.link.text().strip() and not active))
        self.stop.setVisible(active)
        self.stop.setToolTip('Stop this laptop' if self.solo else 'Stop this session' if host else 'Stop this backup')
        self.selectAdapter.setVisible(not r and len(self.options)>1)
        self.page.setVisible(not playing)
        self.monitor.setVisible(playing)
        self.controls.setVisible(active)
        idle=[key for key,peer in peers.items() if playing and not peer.get('running')]
        self.network.setText('Single laptop' if self.solo else 'Check laptops' if idle else f'{total} connected' if paired and len(peers)==needed else
                             f'{len(peers)+1} of {total} connected' if paired else
                             'Ethernet' if not mesh else f'{count} nearby')
        color='#18a365' if not idle and paired and len(peers)==needed else '#d8890a' if paired else '#9a9ca5'
        if self.network.property('indicator')!=color:
            self.network.setProperty('indicator',color)
            self.network.setIcon(glyph('dot',color))
        role='A' if host else None
        if paired:
            role=mesh.role
        elif group:
            role=next((key for key,value in group.items() if value==mesh.me),None)
        self.art.display(role,set(peers) if paired else set(group),total)
        if not active:
            self.heading.setText('' if self.solo else ('  /  '+('Primary A' if host else 'Backup '+role)) if paired else '')
        sound_text=('Unmute' if prepared or host else 'Muted') if muted else 'Sound on'
        if self.sound.text()!=sound_text:
            self.sound.setText(sound_text)
        if prepared and self.sound.shortcut().isEmpty():
            self.sound.setShortcut('M')
        self.sound.setIcon(self.icons['mute' if muted else 'sound'])
        self.sound.setEnabled(prepared or host and not active)
        self.sound.setToolTip('Turn sound on (M)' if muted else 'Mute this laptop (M)')
        self.initialSound.setText(self.sound.text())
        self.initialSound.setIcon(self.sound.icon())
        self.initialSound.setToolTip('Start with sound' if muted else 'Start muted')
        self.initialSound.setEnabled(host and not active)
        for b in (self.showvideo,self.full):
            b.setEnabled(prepared)
        seconds=output.get('remaining',0)
        goal=r.config['target'] if active and getattr(r,'config',None) else self.delay.value()*60
        self.clock.setText(clock(seconds))
        self.target.setText(clock(goal))
        self.bar.setRange(0,goal)
        self.bar.setValue(min(int(seconds),goal))
        self.remaining.setVisible(prepared and not playing and seconds<goal)
        self.remaining.setText(clock(goal-seconds))
        title='Choose how to play'
        detail=tip if mesh else 'Play on one laptop or connect two or three by Ethernet.'
        alert=''
        if paired:
            title='Set up playback' if host else 'Waiting for the host'
            if len(peers)==needed:
                detail='Playback starts automatically when A is ready.'
                if host:
                    detail='All laptops will start muted.' if muted else 'One link for all laptops. Sound plays on A.'
            if self.solo:
                title='Play on this laptop'
                detail='Automatic DVR recovery. No other laptop needed.'
            elif host and len(peers)<needed:
                detail='You can start now. Connected backups will follow this link.'
            elif not host:
                detail='A can send the link, or you can start on this laptop only.'
            if r.notice and not active and r.notice not in ('Stopped','Playback complete'):
                alert=r.notice
        elif group:
            title='Pair these laptops'
            detail='Confirm the laptop count and code on every screen.'
        elif mesh and not mesh.error:
            title='Choose your role'
            detail='Choose Host on A and Join as backup on the other laptop(s).' if count in (1,2) else tip
        if active:
            title='Connecting to YouTube'
            detail=r.notice
            if prepared:
                title='Filling the buffer' if seconds<goal else 'Checking the stream'
                detail='Estimated time until playback' if seconds<goal else 'Checking the local video and audio.'
            phase='Paused' if output.get('paused') else 'Playing' if playing else 'Buffering' if prepared else 'Connecting'
            quality=r.config['quality'] if getattr(r,'config',None) else self.quality.currentText()
            self.heading.setText(f'  /  {role}   ·   {phase}   ·   {quality}'+('   ·   '+timing if timing else ''))
            alert=state.get('issue') or ''
            if output.get('paused'):
                alert='Playback paused. Waiting for verified video to resume automatically.'
            if self.view.data[5]:
                alert='Preview unavailable. Use the hall window for video.'
        if fb and fb.attempts and fb.since is not None:
            alert=fb.notice
        if idle:
            alert=alert or 'Check laptop '+' and '.join(idle)+'. Connected, but playback has stopped.'
        if active and (getattr(r,'late',False) or any(peer.get('late') for peer in peers.values())):
            alert=alert or 'A backup joined late. Check picture and sound before switching.'
        if paired and not self.solo and (len(peers)<needed or mesh.error or mesh.ip not in self.options):
            missing=[x for x in group if x!=role and x not in peers]
            warning=' and '.join(missing)+' offline. Check Ethernet for peer sharing.'
            alert=alert or (tip if mesh.error or mesh.ip not in self.options else warning)
        if not active and self.monitor.image is not None:
            self.monitor.image=None
            self.view.clear()
        self.title.setText(title)
        self.subtitle.setText(detail)
        self.status.setText(alert)
        self.status.setVisible(bool(alert))

    def apply_connections(self):
        if not (self.room and self.room.job):
            interface=self.wifi.currentData()
            name=self.venue.text()
            if interface:
                try:
                    command(name,interface)
                except ValueError as e:
                    QMessageBox.warning(self,'Wi-Fi backup',str(e))
                    return
            self.savedVenue=(name,interface) if interface else None
            if self.room:
                self.room.venue=self.savedVenue
        self.details.accept()

    def connections(self):
        name,interface=self.savedVenue or ('',None)
        self.wifi.setCurrentIndex(max(0,self.wifi.findData(interface)))
        self.venue.setText(name)
        self.venue.setEnabled(bool(interface) and not (self.room and self.room.job))
        self.details.adjustSize()
        self.details.open()
        self.done.setFocus()

    def eventFilter(self,obj,event):
        if obj is getattr(self,'link',None) and event.type() in (QEvent.FocusIn,QEvent.FocusOut):
            self.entry.setProperty('focus',event.type()==QEvent.FocusIn)
            self.entry.style().unpolish(self.entry)
            self.entry.style().polish(self.entry)
        return super().eventFilter(obj,event)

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
