"""Produce offline desktop folders on a Mac from staged, platform-specific wheels."""
import os
import plistlib
from pathlib import Path
import shutil
import subprocess as sp
import sys

from media import fetch

root=Path(__file__).resolve().parent.parent
work=Path(sys.argv[1]).resolve()
out=Path(sys.argv[2]).resolve()
out.mkdir(exist_ok=True,parents=True)
fetch(work/'media')
name='Live Stream Control'
qt={'QtCore','QtWidgets','QtGui','QtNetwork','QtDBus','QtOpenGL','QtSvg'}
def filtered(parent, names):
    d=Path(parent)
    skip={'__pycache__','.DS_Store','pip','bin-disabled','ffmpeg','patool','pip-26.3.1.dist-info'}
    if d.name in ('mac','win'):
        skip.update({'bin','Scripts'})
        skip.update(n for n in names if n.startswith(('ffmpeg_binaries-','patool-')))
    if d.name=='imageformats':
        skip.update({'qpdf.dll','libqpdf.dylib'})
    if d.name=='PySide6':
        skip.update(n for n in names if n.endswith('.exe') or 'pyside6qml' in n)
        for n in names:
            if n.startswith('Qt') and n!='Qt' and n.split('.')[0].replace('Qt6','Qt') not in qt:
                skip.add(n)
        skip.update({'qml','translations','typesystems','include','scripts','glue','metatypes','resources','libexec'})
    if d.name=='Qt' and d.parent.name=='PySide6':
        skip.update({'qml','translations','libexec','resources','metatypes'})
    if d.name=='lib' and d.parent.name=='Qt':
        skip.update(n for n in names if n.endswith('.framework') and n.split('.')[0] not in qt)
    if d.name=='plugins' and d.parent.name in ('PySide6','Qt'):
        skip.update(set(names)-{'platforms','styles','imageformats','tls','networkinformation','iconengines'})
    if d.name=='bin' and d.parent.name.startswith('cpython'):
        skip.update(set(names)-{'python3.12','python3','python'})
    return skip


def stage(folder,mac):
    kind='mac' if mac else 'win'
    runtime=folder/'runtime'
    pattern='cpython-3.12.*-'+('macos-aarch64-none' if mac else 'windows-x86_64-none')
    src=next((work/'runtimes').glob(pattern))
    shutil.copytree(src,runtime,ignore=filtered,symlinks=True)
    lib=runtime/('lib/python3.12/site-packages' if mac else 'Lib/site-packages')
    shutil.copytree(work/kind,lib,ignore=filtered,symlinks=True,dirs_exist_ok=True)
    for module in ('continuity','desktop'):
        dst=folder/'app'/module
        dst.mkdir(exist_ok=True,parents=True)
        for f in (root/module).glob('*.py'):
            if f.name not in ('package.py','media.py','icons.py','live_check.py','pair_rehearsal.py','late_rehearsal.py','timing_rehearsal.py'):
                shutil.copy2(f,dst)
    tools=folder/'media'
    tools.mkdir()
    for t in ('ffmpeg','ffprobe'):
        shutil.copy2(work/'media'/(t+('-darwin-arm64' if mac else '-win32-x64')),tools/(t+('' if mac else '.exe')))
    shutil.copy2(root/'desktop'/'NOTICES.txt',folder)


def macos():
    dest=out/(name+'.app')/'Contents'
    main=dest/'MacOS'
    main.mkdir(parents=True)
    stage(dest/'Resources',True)
    info=dict(CFBundleDisplayName=name,CFBundleName=name,CFBundleIdentifier='org.livestreamcontrol.desktop',
              CFBundleVersion='6',CFBundleShortVersionString='0.5.1',CFBundleExecutable='LiveStream',
              CFBundlePackageType='APPL',LSMinimumSystemVersion='14.0',NSHighResolutionCapable=True,
              NSLocalNetworkUsageDescription='Discover and connect to the other receivers on your Ethernet switch.')
    if (work/'Control.icns').is_file():
        shutil.copy2(work/'Control.icns',dest/'Resources')
        info['CFBundleIconFile']='Control.icns'
    (dest/'Info.plist').write_bytes(plistlib.dumps(info))
    sp.run(['clang','-arch','arm64','-mmacosx-version-min=14.0','-O2',root/'desktop/launcher.c','-o',main/'LiveStream'],check=True)
    sp.run(['codesign','--force','--sign','-',dest.parent],check=True)


def windows():
    dest=out/'Windows'/name
    dest.mkdir(parents=True)
    stage(dest,False)
    zig=work/'tools/ziglang/zig'
    cmd=[zig,'build-exe','-target','x86_64-windows-gnu','-O','ReleaseSmall','-lc','-luser32',
         '--subsystem','windows',root/'desktop/launcher.c']
    if (work/'Control.ico').is_file():
        rc=work/'control.rc'
        rc.write_text('1 ICON "Control.ico"\n')
        cmd.append(rc.name)
    sp.run([*cmd,'-femit-bin='+str(dest/(name+'.exe'))],check=True,cwd=work,
           env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(work/'zig-cache'),ZIG_LOCAL_CACHE_DIR=str(work/'zig-local')))

if sys.argv[3] in ('mac','both'):
    macos()
if sys.argv[3] in ('win','both'):
    windows()
