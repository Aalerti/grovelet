from PIL import Image, ImageDraw, ImageFont
import glob,os
A='/home/user/grovelet/app/'
def icon(n,pad=0.0,bg=True,round_=True):
    k=4; N=n*k; im=Image.new('RGBA',(N,N),(0,0,0,0)); d=ImageDraw.Draw(im)
    o=N*pad; w=N-2*o
    if bg: d.rounded_rectangle([o,o,N-o,N-o],radius=w*0.22 if round_ else 0,fill='#ffffff')
    f=ImageFont.truetype(A+'assets/fonts/GolosText.ttf',int(w*0.72)); f.set_variation_by_axes([700])
    b=d.textbbox((0,0),'G',font=f); gw,gh=b[2]-b[0],b[3]-b[1]; r=w*0.085; gap=w*0.045
    tot=gw+gap+2*r; x=o+(w-tot)/2; y=o+(w-gh)/2
    d.text((x-b[0],y-b[1]),'G',font=f,fill='#16171a')
    cx=x+gw+gap+r; cy=y+gh-r; d.ellipse([cx-r,cy-r,cx+r,cy+r],fill='#d7261b')
    return im.resize((n,n),Image.LANCZOS)
for p in glob.glob(A+'android/app/src/main/res/mipmap-*/ic_launcher.png'):
    icon(Image.open(p).width).save(p)
for p in glob.glob(A+'macos/Runner/Assets.xcassets/AppIcon.appiconset/*.png'):
    icon(Image.open(p).width,0.09).save(p)
icon(256).save(A+'windows/runner/resources/app_icon.ico',sizes=[(s,s) for s in (16,24,32,48,64,128,256)])
icon(256).save(A+'assets/icon.png')
