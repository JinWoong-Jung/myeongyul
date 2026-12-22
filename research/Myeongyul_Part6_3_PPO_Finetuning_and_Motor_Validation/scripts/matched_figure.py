"""Comparison at the independently calibrated 0.20 m/s operating point."""
import os
from pathlib import Path
import numpy as np
import pandas as pd
ROOT=Path(__file__).resolve().parents[1]
os.environ["MPLCONFIGDIR"]=str(ROOT.parent/"p63scratch/mpl")
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib import font_manager
def main():
    font=Path("C:/Windows/Fonts/malgun.ttf")
    if font.is_file():font_manager.fontManager.addfont(str(font));plt.rcParams["font.family"]=font_manager.FontProperties(fname=font).get_name()
    plt.rcParams.update({"font.size":10,"axes.spines.top":False,"axes.spines.right":False,"axes.unicode_minus":False})
    c=pd.read_csv(ROOT/"Candidate_Comparison.csv").set_index("pack").loc[["S0","K210","KA"]]
    q=pd.read_csv(ROOT/"data/matched_gait_quality.csv").set_index("pack").loc[c.index]
    x=np.arange(3);colors=["#328388","#b45635","#5b5d98"]
    fig,ax=plt.subplots(2,2,figsize=(10.7,7.4));fig.subplots_adjust(left=.085,right=.965,top=.84,bottom=.10,wspace=.32,hspace=.58)
    fig.suptitle("실제 0.20 m/s에서 비교한 모터 세 조합",x=.082,y=.96,ha="left",fontsize=19,fontweight="bold")
    fig.text(.082,.897,"대표 상체 1.497 kg  ·  후보별 2개 평가 seed × 양쪽 선행발  ·  20초 보행",ha="left",color="#45575d")
    a=ax[0,0];bars=a.bar(x,c.cal_min_gap_mm,color=colors,width=.52);a.axhline(0,color="#444",lw=.9)
    a.bar_label(bars,fmt="%.2f",padding=4);a.set_ylim(-4.4,11.4);a.set_title("양발 CAD 형상의 최소 간극",loc="left",fontweight="bold");a.set_ylabel("간극 (mm)")
    a=ax[0,1]
    for off,col,title,color in [(-.24,"cal_knee_sat_pct","무릎","#2e7981"),(0,"cal_ankle_pitch_sat_pct","발목 Pitch","#d18b55"),(.24,"cal_hiproll_sat_pct","Hip Roll","#515783")]:
        bars=a.bar(x+off,c[col],.23,label=title,color=color);a.bar_label(bars,fmt="%.1f",fontsize=8,padding=2)
    a.set_ylim(0,39);a.set_ylabel("포화 시간 (%)");a.set_title("관절별 반복 포화",loc="left",fontweight="bold");a.legend(ncol=3,fontsize=8,frameon=False,loc="upper left")
    a=ax[1,0];bars=a.bar(x,q.both_support_pct,color=colors,width=.52);a.bar_label(bars,fmt="%.2f",padding=4)
    a.axhline(8,ls="--",lw=1,color="#777");a.text(2.46,8.07,"탐색 기준 8%",ha="right",va="bottom",fontsize=8)
    a.set_ylim(0,10);a.set_title("양발이 함께 하중을 지지한 시간",loc="left",fontweight="bold");a.set_ylabel("양발 지지 (%)")
    a=ax[1,1];bars=a.bar(x,q.impact_30ms_p95_BW,color=colors,width=.52);a.bar_label(bars,fmt="%.2f",padding=4)
    a.axhline(1.8,ls="--",lw=1,color="#555");a.text(.97,1.84,"1.8 BW",ha="right",transform=a.get_yaxis_transform(),fontsize=8)
    a.set_ylim(0,4.1);a.set_title("착지 후 30 ms 수직력 피크 P95",loc="left",fontweight="bold");a.set_ylabel("체중 배수 (BW)")
    for a in ax.flat:a.set_xticks(x,c.index);a.grid(axis="y",alpha=.14);a.set_axisbelow(True)
    fig.text(.085,.023,"간극은 4회 중 최솟값. 나머지는 4회 평균. 포화율은 좌우 중 더 큰 값. BW는 로봇 중량 mg.",fontsize=8.7,color="#45575d")
    fig.savefig(ROOT/"figures/17_matched_motor_tradeoffs.png",dpi=180,facecolor="white");plt.close(fig)
if __name__=="__main__":main()

