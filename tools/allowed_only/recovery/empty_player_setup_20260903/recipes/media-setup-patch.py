from pathlib import Path
p = Path(r".\x.js")
s = p.read_text(encoding="utf-8")
replacements = [
    (
        "var OL=P.load;P.load=function(){var d=mediaDecision(routeVideoId());if(d!=='open'){",
        "var OL=P.load;P.load=function(){var v=routeVideoId(),d=v?mediaDecision(v):'open';if(d!=='open'){",
    ),
    (
        "var ws=function(val){var d=mediaDecision(routeVideoId());if(d!=='open'){",
        "var ws=function(val){var v=routeVideoId(),d=v?mediaDecision(v):'open';if(d!=='open'){",
    ),
    (
        "var nc=function(x){var d=mediaDecision(routeVideoId());if(d!=='open'&&x&&typeof x=='object'){",
        "var nc=function(x){var v=routeVideoId(),d=v?mediaDecision(v):'open';if(d!=='open'&&x&&typeof x=='object'){",
    ),
]
for old, new in replacements:
    if old not in s:
        raise SystemExit(f"missing marker: {old}")
    s = s.replace(old, new, 1)
p.write_text(s, encoding="utf-8")
