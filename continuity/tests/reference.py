"""Generate a clean PCM comparison from the synthetic MPEG-TS source."""
import os,subprocess,shutil
from pathlib import Path
root=Path(os.environ['LAB'])
p=subprocess.Popen(['mpv','--no-config','--cache=no','--demuxer-readahead-secs=1',
                    '--no-video','--ao=pcm','--ao-pcm-waveheader=no','--audio-format=s16',
                    '--ao-pcm-file='+str(root/'reference.raw'),'--no-terminal','-'],stdin=subprocess.PIPE)
with p.stdin:
    for i in range(900):
        with (root/'media'/f'{i:05d}.ts').open('rb') as f:
            shutil.copyfileobj(f,p.stdin)
if p.wait():raise SystemExit('Reference decode failed')
