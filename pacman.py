#!/usr/bin/env python3
"""Pixel Pac-Man contribution graph. Own code, SMIL only.
Real data via GitHub GraphQL when GITHUB_TOKEN present (Action);
graceful deterministic fallback locally/offline."""
import json, os, sys, urllib.request
from pathlib import Path
HERE=Path(__file__).resolve().parent
USER="Bee92-exe"
COLORS=["#161b22","#0e4429","#006d32","#26a641","#39d353"]
def fetch_levels():
    token=os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if not token: return None
    q={"query":"query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{totalContributions weeks{contributionDays{contributionCount weekday}}}}}}","variables":{"login":USER}}
    req=urllib.request.Request("https://api.github.com/graphql",data=json.dumps(q).encode(),headers={"Authorization":f"Bearer {token}","User-Agent":"seven-days-pacman","Content-Type":"application/json"})
    try:
        with urllib.request.urlopen(req,timeout=15) as r: d=json.loads(r.read())
        cal=d["data"]["user"]["contributionsCollection"]["contributionCalendar"]
        weeks=[]
        for w in cal["weeks"]:
            days=[0]*7
            for day in w["contributionDays"]:
                c=day["contributionCount"]; days[day["weekday"]]=0 if c==0 else 1 if c<=2 else 2 if c<=5 else 3 if c<=9 else 4
            weeks.append(days)
        return weeks[-52:], cal["totalContributions"]
    except Exception as e:
        print(f"pacman graphql fallback ({e})",file=sys.stderr); return None
def fallback():
    # deterministic pattern, denser toward recent weeks (shape only, labelled in comment)
    weeks=[]
    for x in range(52):
        col=[]
        for y in range(7):
            v=(x*7+y*13+x*y)%11
            base=0 if x<30 and v<7 else 1 if v<5 else 2 if v<8 else 3 if v<10 else 4
            col.append(base if x>18 or v>8 else 0)
        weeks.append(col)
    return weeks,None
def ghost(x,y,color,delay):
    # pixel ghost body with eyes, follows pacman path offset by delay via same animateMotion
    return f'''<g transform="translate({60-delay*28:.0f},70)"><animateMotion dur="28s" repeatCount="indefinite" begin="-{delay}s" path="M60,70 H1140 V94 H60 V118 H1140 V142 H60 V166 H1140 V190 H60 V214 H1140"/>
    <path d="M-11,10 V-2 A11,11 0 0 1 11,-2 V10 L7,5 L3,10 L0,5 L-4,10 L-7,5 Z" fill="{color}"/>
    <circle cx="-4" cy="-2" r="3" fill="#fff"/><circle cx="4" cy="-2" r="3" fill="#fff"/>
    <circle cx="-3" cy="-2" r="1.6" fill="#2121ff"/><circle cx="5" cy="-2" r="1.6" fill="#2121ff"/></g>'''
def build(out=None):
    got=fetch_levels(); weeks,total=got if got else fallback()
    while len(weeks)<52: weeks.insert(0,[0]*7)
    parts=['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1200 270" width="1200" height="270" shape-rendering="crispEdges">',
           f'<!-- Pac-Man contributions: {"real GraphQL data" if got else "fallback pattern, Action regenerates with real data"} -->',
           '<rect width="1200" height="270" fill="#0d1117"/>',
           '<rect x="24" y="24" width="1152" height="222" fill="none" stroke="#2121ff" stroke-width="4"/>',
           '<rect x="36" y="36" width="1128" height="198" fill="none" stroke="#2121ff" stroke-width="2" opacity="0.55"/>',
           f'<text x="60" y="58" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="17" fill="#f7f1e6">contributions, eaten one day at a time{(" — "+str(total)+" this year") if total else ""}</text>']
    # dots: contribution cells as pellets, fade as pacman passes (approx timing by snake order)
    order=[]
    for y in range(7):
        xs=range(52) if y%2==0 else range(51,-1,-1)
        for x in xs: order.append((x,y))
    for idx,(x,y) in enumerate(order):
        lvl=weeks[x][y]; cx=60+x*21; cy=70+y*24
        if lvl==0:
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="2.5" fill="#30363d"/>')
        else:
            r=3+lvl*1.4; t=idx/len(order)*28
            parts.append(f'<circle cx="{cx}" cy="{cy}" r="{r:.1f}" fill="{COLORS[lvl]}"><animate attributeName="opacity" values="1;1;0.15;0.15;1" keyTimes="0;{max(t/28-0.001,0):.3f};{min(t/28+0.01,0.99):.3f};0.98;1" dur="28s" repeatCount="indefinite"/></circle>')
    # ghosts behind pacman
    for color,delay in [("#ff0000",1.2),("#ffb8ff",2.0),("#00ffff",2.8),("#ffb847",3.6)]:
        parts.append(ghost(0,0,color,delay))
    # pacman with chomping mouth
    parts.append('''<g transform="translate(60,70)"><animateMotion dur="28s" repeatCount="indefinite" rotate="auto" path="M60,70 H1140 V94 H60 V118 H1140 V142 H60 V166 H1140 V190 H60 V214 H1140"/>
    <path fill="#ffe600" d="M0,0 L13,-8 A15,15 0 1,0 13,8 Z"><animate attributeName="d" values="M0,0 L13,-8 A15,15 0 1,0 13,8 Z;M0,0 L15,-1 A15,15 0 1,0 15,1 Z;M0,0 L13,-8 A15,15 0 1,0 13,8 Z" dur="0.36s" repeatCount="indefinite"/></path>
    <circle cx="2" cy="-7" r="2" fill="#0d1117"/></g>''')
    parts.append('<text x="1140" y="58" text-anchor="end" font-family="ui-monospace,Menlo,Consolas,monospace" font-size="13" fill="#8b949e">READY!</text></svg>')
    svg="\n".join(parts); out=Path(out or HERE/"pacman.svg"); out.write_text(svg)
    print(f"pacman -> {out} ({len(svg)} bytes, {'real' if got else 'fallback'})"); return out
if __name__=="__main__": build()
