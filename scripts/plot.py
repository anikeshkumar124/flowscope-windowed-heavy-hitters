"""Render checked-in benchmark summary to a standalone vector figure."""
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
x=json.loads((ROOT/"results/summary.json").read_text())
out=['<svg xmlns="http://www.w3.org/2000/svg" width="1050" height="430" viewBox="0 0 1050 430">',
     '<rect width="1050" height="430" rx="12" fill="#fff"/>',
     '<g font-family="Arial,sans-serif" fill="#172b42">',
     '<text x="35" y="32" font-size="22" font-weight="bold">Top-10 recall under a bounded slot budget</text>',
     '<text x="35" y="53" font-size="12" fill="#51657b">Mean across 8 paired seeds; aligned 2,000-event windows</text>']
methods=[("cumulative_ss","Cumulative","#64748b"),("tumbling_ss","Tumbling","#a16207"),
         ("window_ss_lower","Windowed · lower","#0369a1"),("window_ss_upper","Windowed · upper","#7c3aed"),
         ("window_reservoir","Reservoir","#15803d")]
for j,scenario in enumerate(["stationary","abrupt","recurrent"]):
    left=64+328*j; top=100; width=255; height=240
    out.append(f'<text x="{left+width/2}" y="87" font-size="16" text-anchor="middle" font-weight="bold">{scenario.title()}</text>')
    for v in [0,.25,.5,.75,1]:
        y=top+height*(1-v)
        out.append(f'<line x1="{left}" x2="{left+width}" y1="{y}" y2="{y}" stroke="#d9e2ec"/>')
        if j==0: out.append(f'<text x="{left-9}" y="{y+4}" text-anchor="end" font-size="11">{v:.2f}</text>')
    for i,b in enumerate([128,256,512]):
        px=left+width*i/2
        out.append(f'<text x="{px}" y="{top+height+20}" font-size="12" text-anchor="middle">{b}</text>')
    for method,_,color in methods:
        data=sorted([r for r in x['summary'] if r['scenario']==scenario and r['method']==method],key=lambda r:r['budget'])
        pts=[(left+width*i/2,top+height*(1-r['mean_recall'])) for i,r in enumerate(data)]
        out.append('<polyline fill="none" stroke="%s" stroke-width="2.5" points="%s"/>'%(color," ".join(f"{a},{b}" for a,b in pts)))
        for a,b in pts: out.append(f'<circle cx="{a}" cy="{b}" r="3.8" fill="{color}"/>')
out.append('<text x="525" y="382" text-anchor="middle" font-size="12" fill="#51657b">Retained slot budget (not equal bytes)</text>')
for i,(_,label,color) in enumerate(methods):
    xx=35+200*i
    out.append(f'<rect x="{xx}" y="399" width="13" height="5" rx="2" fill="{color}"/><text x="{xx+19}" y="407" font-size="12">{label}</text>')
out.append('</g></svg>')
(ROOT/"results/recall.svg").write_text("\n".join(out)+"\n")
