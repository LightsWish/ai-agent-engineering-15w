import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "NotoSansCJK-Regular" in f or "NotoSansCJK-Bold" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"]="Noto Sans CJK KR"
W1=["<|im_start|>","user","\\n"]; W2=["<|im_end|>","\\n","<|im_start|>","assistant","\\n","<think>","\\n"]
cases=[("① 안녕","10 + 2 = 12",["안","녕"]),
       ("② 안녕 안녕 안녕","10 + 2 + 1 + 1 = 14",["안","녕","␣안녕","␣안녕"]),
       ("③ 안녕 ×10","10 + 2 + 1×9 = 21",["안","녕"]+["␣안녕"]*9),
       ("④ 빛의소원","10 + 4 = 14",["빛","의","소","원"])]
width={"<|im_start|>":2.2,"<|im_end|>":2.0,"assistant":1.75,"<think>":1.4,"user":1.0,"\\n":0.7,"␣안녕":1.35}
GR=("#F1EFE8","#5F5E5A"); PU=("#EEEDFE","#534AB7"); AM=("#FAEEDA","#854F0B")
MAXX=15.5; H=0.85; G=0.1
fig,ax=plt.subplots(figsize=(11,13),dpi=170); ax.axis("off")
y=0
for name,eq,content in cases:
    toks=[(t,"w") for t in W1]+[(t,"c") for t in content]+[(t,"w") for t in W2]
    ax.text(0,y,f"{name}",fontsize=15,weight="bold",color="#222",va="bottom")
    ax.text(MAXX,y,f"{len(toks)}토큰 = {eq}",fontsize=14,color="#222",va="bottom",ha="right")
    y-=H+0.25; x=0
    for t,kind in toks:
        w=width.get(t,0.8)
        if x+w>MAXX: x=0; y-=H+G
        fc,ec=GR if kind=="w" else (AM if t.startswith("␣") else PU)
        ax.add_patch(FancyBboxPatch((x,y),w,H,boxstyle="round,pad=0.02,rounding_size=0.1",fc=fc,ec=ec,lw=1.2))
        ax.text(x+w/2,y+H/2,t,ha="center",va="center",fontsize=11 if kind=="w" else 15,color=ec,weight="normal" if kind=="w" else "bold")
        x+=w+G
    y-=1.3
ax.set_xlim(-0.2,MAXX+0.2); ax.set_ylim(y+0.6,2.0)
ly=1.2; lx=0
for (fc,ec),lab in [(GR,"포장 10토큰(항상 같음)"),(PU,"글자 하나 = 토큰 하나"),(AM,"띄어쓰기+안녕 = 토큰 하나")]:
    ax.add_patch(FancyBboxPatch((lx,ly),0.55,0.4,boxstyle="round,pad=0.02",fc=fc,ec=ec)); ax.text(lx+0.75,ly+0.2,lab,va="center",fontsize=12,color="#333"); lx+=5.3
ax.text(MAXX/2,2.0,"qwen3.5:4b가 실제로 읽은 토큰 (Qwen3.5-4B 토크나이저, Ollama 측정값과 모두 일치, 2026-11-29)",ha="center",fontsize=13,va="bottom")
plt.savefig("figures/fig_token_tiles_v2.png",bbox_inches="tight",facecolor="white"); print("ok")
