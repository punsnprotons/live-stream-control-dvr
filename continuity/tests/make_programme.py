"""Generate a synthetic 90-minute 1080p test programme. macOS say only generates fixtures."""
import sys,subprocess as sp, pathlib, shutil
dest=pathlib.Path(sys.argv[1]).resolve()
dest.mkdir(exist_ok=True)
words=[]
for n in 'zero one two three four five six seven eight nine'.split():
    f=dest.parent/(n+'.pcm')
    if not f.exists():
        sp.run(['say','-v','Samantha','-r','175','-o',str(f.with_suffix('.aiff')),n],check=True)
        sp.run(['ffmpeg','-loglevel','error','-i',str(f.with_suffix('.aiff')),'-ar','48000','-ac','1','-f','s16le',str(f)],check=True)
    words.append(f.read_bytes())
def run(args):
    sp.run(['ffmpeg','-nostdin','-loglevel','error','-y',*args],check=True,cwd=dest.parent)
run('-f lavfi -i testsrc2=size=1920x1080:rate=30 -t 6 -c:v libx264 -threads 4 -preset veryfast -b:v 2300k -g 60 -bf 0 -sc_threshold 0 cycle.mp4'.split())
cmd='ffmpeg -loglevel error -stream_loop -1 -i cycle.mp4 -f s16le -ar 48000 -ac 1 -i pipe:0 -t 5400 -c:v copy -c:a aac -b:a 96k -ac 2 -f hls -hls_time 6 -hls_list_size 0 -hls_flags independent_segments+temp_file -hls_segment_filename'.split()
p=sp.Popen(cmd+[str(dest/'%05d.ts'),str(dest/'index.m3u8')],cwd=dest.parent,stdin=sp.PIPE)
for i in range(900):
    p.stdin.write(b''.join(words[int(n)].ljust(96000,b'\0') for n in f'{i:03d}{i:03d}'))
p.stdin.close()
assert p.wait()==0 and len(list(dest.glob('*.ts')))==900
print('900 spoken pairs generated')
