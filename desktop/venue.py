"""Opt-in Wi-Fi fallback. Never accept network settings from another receiver."""
import os
from pathlib import Path
import re
import subprocess
import sys
import time


def command(profile, interface, platform=sys.platform):
    # One previously tested network. No passwords, shell or profile changes.
    if not profile.strip() or profile.startswith('-') or any(ord(c)<32 for c in profile):
        raise ValueError('Enter a saved Wi-Fi name.')
    if platform=='darwin' and re.fullmatch(r'en[0-9]+',interface):
        return ['/usr/sbin/networksetup','-setairportnetwork',interface,profile]
    if platform=='win32' and interface:
        exe=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'netsh.exe'
        return [str(exe),'wlan','connect','name='+profile,'interface='+interface]
    raise ValueError('Select the Wi-Fi adapter on a Mac or Windows laptop.')


def join(profile, interface):
    result=subprocess.run(command(profile,interface), stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                          timeout=12, creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    return result.returncode==0


class VenueFallback:
    """Each laptop watches only its direct input, even while a peer covers the gap."""
    def __init__(self,profile,interface,connect=join,clock=time.monotonic):
        self.profile,self.interface=profile,interface
        self.connect,self.clock=connect,clock
        self.notice='Venue Wi-Fi armed'
        self.since=self.retry=None
        self.attempts=0
        self.latest=-1
        self.last_progress=clock()

    def check(self,healthy,latest):
        now=self.clock()
        if latest>self.latest:
            self.latest=latest
            self.last_progress=now
        if healthy and now-self.last_progress<20:
            if self.since is not None and self.attempts:
                self.notice='Stream recovered. Check Wi-Fi in system settings.'
            self.since=self.retry=None
            return
        if self.since is None:
            self.since=now
            self.retry=now+12
        if now<self.retry:
            return
        self.notice='Requesting venue Wi-Fi…'
        self.attempts+=1
        try:
            ok=self.connect(self.profile,self.interface)
        except (ValueError,OSError,subprocess.SubprocessError):
            ok=False
        self.notice=('Wi-Fi requested. Waiting for live video.' if ok else
                     'Wi-Fi request failed. Check the saved network.')
        self.retry=self.clock()+45

    def watch(self,room,cancel):
        while not cancel.wait(.5):
            node=room.node
            # A scheduled link or an unsupported source can wait indefinitely.
            # Never switch the radio until this session has seen a live playlist.
            if node is None:
                continue
            if node.store.end is not None:
                return
            self.check(node.available and node.fail_streak<4,node.latest_local)
