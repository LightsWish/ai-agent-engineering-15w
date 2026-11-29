import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager as fm
for f in fm.findSystemFonts():
    if "NotoSansCJK-Regular" in f: fm.fontManager.addfont(f)
plt.rcParams["font.family"]="Noto Sans CJK KR"
labels=["안녕","안녕 ×3","안녕 ×10","빛의소원"]; wrap=[10]*4; body=[2,4,11,4]; pred=[None,36,22,14]
fig,ax=plt.subplots(figsize=(11,5),dpi=160)
ax.bar(labels,wrap,color="#D3D1C7",edgecolor="#5F5E5A",label="포장(역할 표지) 10")
ax.bar(labels,body,bottom=wrap,color="#AFA9EC",edgecolor="#534AB7",label="내용(보낸 글)")
for i,(w,b) in enumerate(zip(wrap,body)):
    ax.text(i,(max(w+b,pred[i])+1.0) if pred[i] and abs(pred[i]-(w+b))<2 else w+b+0.6,f"측정 {w+b}",ha="center",fontsize=12,weight="bold",color="#222")
    if pred[i]: ax.plot([i-0.38,i+0.38],[pred[i]]*2,color="#D85A30",lw=2,ls="--"); ax.text(i+0.4,pred[i],f"예측 {pred[i]}",va="center",fontsize=10,color="#993C1D")
ax.set_ylabel("모델이 읽은 입력 토큰 수",fontsize=11); ax.set_ylim(0,40)
ax.spines[["top","right"]].set_visible(False); ax.legend(loc="upper left",frameon=False,fontsize=10)
ax.set_title("같은 말을 반복해도 포장은 한 번만 붙는다 (qwen3.5:4b, Ollama, 2026-11-29 실측)",fontsize=12)
plt.savefig("figures/fig_tokens_wrap_vs_content.png",bbox_inches="tight",facecolor="white"); print("ok")
