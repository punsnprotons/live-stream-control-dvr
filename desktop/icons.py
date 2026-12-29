from app import QApplication, logo, Path, Qt, sys
app=QApplication([])
art=logo()
root=Path(sys.argv[1])
dir=root/'Control.iconset'
dir.mkdir(exist_ok=True)
for size in [16,32,128,256,512]:
    for scale in (1,2):
        dim=size*scale
        file=dir/f'icon_{size}x{size}{"@2x" if scale==2 else ""}.png'
        assert art.scaled(dim,dim,Qt.KeepAspectRatio,Qt.SmoothTransformation).save(str(file))
assert art.scaled(256,256,Qt.KeepAspectRatio,Qt.SmoothTransformation).save(str(root/'Control.ico'))
