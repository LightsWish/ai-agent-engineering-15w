import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "NotoSansCJK-Regular" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"]="Noto Sans CJK KR"
fig,ax=plt.subplots(figsize=(12,5.6),dpi=160); ax.set_xlim(0,120); ax.set_ylim(0,56); ax.axis("off")
def box(x,y,w,h,t,s,fc,ec):
    ax.add_patch(FancyBboxPatch((x,y),w,h,boxstyle="round,pad=0.4,rounding_size=1.5",fc=fc,ec=ec,lw=1.2))
    ax.text(x+w/2,y+h*0.64,t,ha="center",va="center",fontsize=13,weight="bold",color="#222")
    ax.text(x+w/2,y+h*0.28,s,ha="center",va="center",fontsize=10,color="#444")
P=("#EEEDFE","#534AB7"); T=("#E1F5EE","#0F6E56"); G=("#F1EFE8","#5F5E5A"); C=("#FAECE7","#993C1D")
box(2,38,22,12,"① 사용자 요청","\"자막 글자 수 세어 줘\"",*G)
box(34,38,24,12,"② 모델(LLM)","요청서만 쓴다",*P)
box(68,38,24,12,"③ 검사(코드)","허용 도구? 인자 맞나?",*C)
box(68,10,24,12,"④ 실행(파이썬 함수)","len(text) = 21",*T)
box(34,10,24,12,"⑤ 결과를 기록에 추가","role = tool",*G)
box(96,38,22,12,"거부","실행하지 않음",*C)
box(2,10,22,12,"⑥ 최종 답","요청서가 없을 때",*G)
kw=dict(arrowstyle="-|>",lw=1.4,color="#555",mutation_scale=14)
a=lambda p,q:ax.annotate("",xy=q,xytext=p,arrowprops=kw)
a((24.8,44),(33.2,44)); a((58.8,44),(67.2,44)); a((92.8,44),(95.2,44))
a((80,37.2),(80,22.8)); a((67.2,16),(58.8,16)); a((46,22.8),(46,37.2)); a((33.2,41),(24.8,20))
ax.text(96.5,34,"검사 실패 시",fontsize=9,color="#993C1D")
ax.text(47.5,29.5,"다음 회차:\n기록 전체를\n다시 보냄",fontsize=9,color="#534AB7",va="center")
ax.text(26.5,30,"도구 요청\n없으면",fontsize=9,color="#444",ha="right")
ax.text(60,2,"모델은 실행 권한이 없다. 실행 여부는 ③의 코드가 정한다.",ha="center",fontsize=11,color="#222")
plt.savefig("figures/fig_tool_call_roundtrip.png",bbox_inches="tight",facecolor="white"); print("ok")
