"""The Colosseum - FastAPI app + inline SPA (port 8777).

Phase-1 skeleton. Ties together: providers (author rulesets) -> validation ->
deterministic simulation -> replay + Elo. The inline SPA is intentionally minimal;
see ROADMAP.md for the planned UI build-out.

Run:
    pip install -r requirements.txt
    python -m uvicorn arena:app --host 0.0.0.0 --port 8777
Open http://localhost:8777
"""
from __future__ import annotations

import asyncio

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse
from pydantic import BaseModel

import store
from arenas import REGISTRY, get_arena
from engine import elo
from engine.simulation import run_bout
from prompts import build_authoring_prompt, build_repair_prompt, extract_ruleset
from providers import get_provider, provider_status, set_key

app = FastAPI(title="The Colosseum")
store.init()


# --- models ---------------------------------------------------------------

class FighterSpec(BaseModel):
    nickname: str
    provider: str
    model: str
    system_prompt: str = ""


class MatchRequest(BaseModel):
    arena: str = "gladiator"
    fighters: list[FighterSpec]
    seed: int = 42


class KeyRequest(BaseModel):
    provider: str
    key: str


# --- helpers --------------------------------------------------------------

async def _author_ruleset(arena, fighter: FighterSpec) -> dict:
    """Ask a model to author a ruleset; one repair attempt; else a no-op ruleset."""
    provider = get_provider(fighter.provider)
    system, user = build_authoring_prompt(arena)
    if fighter.system_prompt:
        system = f"{system}\n{fighter.system_prompt}"
    raw = await provider.complete(system, user, fighter.model, json_mode=True)
    ruleset = extract_ruleset(raw) or {}

    from engine.ruleset import validate
    errors = validate(ruleset, arena)
    if errors:
        system2, user2 = build_repair_prompt(arena, raw, errors)
        try:
            raw2 = await provider.complete(system2, user2, fighter.model, json_mode=True)
            fixed = extract_ruleset(raw2)
            if fixed and not validate(fixed, arena):
                ruleset = fixed
        except Exception:
            pass
    return ruleset


def _fighter_key(f: FighterSpec) -> str:
    return f"{f.provider}:{f.model}:{f.nickname}"


def _record_elo(arena_id: str, fa: str, fb: str, score_a: float) -> None:
    for scope in (arena_id, "overall"):
        ka, kb = f"{scope}|{fa}", f"{scope}|{fb}"
        ra, rb = store.get_rating(ka), store.get_rating(kb)
        na, nb = elo.update(ra["elo"], rb["elo"], score_a)
        store.set_rating(ka, na,
                         ra["wins"] + (score_a == 1), ra["losses"] + (score_a == 0),
                         ra["draws"] + (score_a == 0.5))
        store.set_rating(kb, nb,
                         rb["wins"] + (score_a == 0), rb["losses"] + (score_a == 1),
                         rb["draws"] + (score_a == 0.5))


# --- routes ---------------------------------------------------------------

@app.get("/health")
async def health():
    return {"ok": True, "arenas": list(REGISTRY), "providers": provider_status()}


@app.get("/arenas")
async def arenas():
    out = []
    for arena_id in REGISTRY:
        a = get_arena(arena_id)
        out.append({"id": a.id, "name": a.name, "description": a.description,
                    "briefing": a.briefing()})
    return out


@app.get("/providers")
async def providers():
    return provider_status()


@app.post("/providers/key")
async def add_key(req: KeyRequest):
    try:
        set_key(req.provider, req.key)
    except (KeyError, ValueError) as e:
        raise HTTPException(400, str(e))
    return {"ok": True}


@app.get("/models")
async def models(provider: str):
    try:
        return {"models": await get_provider(provider).list_models()}
    except KeyError as e:
        raise HTTPException(404, str(e))


@app.post("/matches")
async def create_match(req: MatchRequest):
    if req.arena not in REGISTRY:
        raise HTTPException(404, f"unknown arena {req.arena!r}")
    if len(req.fighters) < 2:
        raise HTTPException(400, "need at least 2 fighters")

    arena = get_arena(req.arena)
    rulesets = await asyncio.gather(*[_author_ruleset(arena, f) for f in req.fighters])

    outcome = run_bout(get_arena(req.arena), list(rulesets), req.seed)
    res = outcome.result

    fighters = [{"spec": f.dict(), "ruleset": rs, "key": _fighter_key(f)}
                for f, rs in zip(req.fighters, rulesets)]
    winner_key = fighters[res.winner]["key"] if res.winner is not None else None

    payload = {
        "arena": req.arena, "seed": req.seed, "reason": res.reason,
        "winner": winner_key, "scores": res.scores, "fighters": fighters,
        "validation_errors": outcome.errors,
    }
    match_id = store.save_match(req.arena, req.seed, winner_key, res.reason, payload)

    # Elo (2-fighter matches only in Phase 1)
    if len(req.fighters) == 2:
        score_a = 1.0 if res.winner == 0 else 0.0 if res.winner == 1 else 0.5
        _record_elo(req.arena, fighters[0]["key"], fighters[1]["key"], score_a)

    return {"match_id": match_id, **payload, "frames": outcome.frames}


@app.get("/leaderboard")
async def leaderboard(arena: str | None = None):
    return store.leaderboard(arena)


@app.get("/", response_class=HTMLResponse)
async def index():
    return SPA


# --- minimal inline SPA (Phase 1) -----------------------------------------

SPA = """<!doctype html>
<html><head><meta charset="utf-8"><title>The Colosseum</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  body{background:#11131a;color:#e7e9ee;font:14px system-ui;margin:0;padding:24px}
  h1{font-weight:800;letter-spacing:.5px} .muted{color:#8a90a2}
  .row{display:flex;gap:16px;flex-wrap:wrap;align-items:flex-end}
  .card{background:#1a1d27;border:1px solid #262a38;border-radius:12px;padding:16px;margin:12px 0}
  label{display:block;font-size:12px;color:#8a90a2;margin:6px 0 2px}
  select,input{background:#0e1017;color:#e7e9ee;border:1px solid #2a2f40;border-radius:8px;padding:8px}
  button{background:#c4453c;color:#fff;border:0;border-radius:8px;padding:10px 18px;font-weight:700;cursor:pointer}
  button:disabled{opacity:.5}
  canvas{background:#0e1017;border:1px solid #262a38;border-radius:12px}
  pre{background:#0e1017;border:1px solid #262a38;border-radius:8px;padding:10px;overflow:auto;max-height:240px}
  .win{color:#5dd58c;font-weight:800}
</style></head><body>
<h1>&#9876;&#65039; THE COLOSSEUM <span class="muted">- AI strategy arena</span></h1>
<p class="muted">Each model authors a ruleset; the deterministic engine runs the fight. (Phase-1 skeleton UI.)</p>

<div class="card">
  <div class="row">
    <div><label>Fighter A - provider</label><select id="pA"></select></div>
    <div><label>model</label><select id="mA"></select></div>
    <div><label>Fighter B - provider</label><select id="pB"></select></div>
    <div><label>model</label><select id="mB"></select></div>
    <div><label>seed</label><input id="seed" type="number" value="42" style="width:80px"></div>
    <button id="fight">FIGHT</button>
  </div>
  <p class="muted" id="status"></p>
</div>

<div class="row">
  <div><canvas id="grid" width="360" height="360"></canvas><div id="result"></div></div>
  <div style="flex:1;min-width:280px">
    <div class="card"><b>Ruleset A</b><pre id="rsA">-</pre></div>
    <div class="card"><b>Ruleset B</b><pre id="rsB">-</pre></div>
  </div>
</div>

<script>
const $=id=>document.getElementById(id);
async function j(u,o){const r=await fetch(u,o);if(!r.ok)throw new Error(await r.text());return r.json();}

async function loadProviders(){
  const ps=await j('/providers');
  for(const sel of [$('pA'),$('pB')]){
    sel.innerHTML='';
    ps.forEach(p=>{const o=document.createElement('option');o.value=p.name;
      o.textContent=p.label+(p.unlocked?'':' (locked)');o.disabled=!p.unlocked;sel.appendChild(o);});
  }
  $('pA').value='house';$('pB').value='house';
  await loadModels('pA','mA');await loadModels('pB','mB');
}
async function loadModels(pid,mid){
  const {models}=await j('/models?provider='+$(pid).value);
  $(mid).innerHTML='';
  (models.length?models:['<none installed>']).forEach(m=>{
    const o=document.createElement('option');o.value=m;o.textContent=m;$(mid).appendChild(o);});
}
$('pA').onchange=()=>loadModels('pA','mA');
$('pB').onchange=()=>loadModels('pB','mB');

let frames=[],timer=null;
function draw(f){
  const c=$('grid'),x=c.getContext('2d'),N=12,s=c.width/N;
  x.clearRect(0,0,c.width,c.height);
  x.strokeStyle='#1d2130';for(let i=0;i<=N;i++){x.beginPath();x.moveTo(i*s,0);x.lineTo(i*s,c.height);x.moveTo(0,i*s);x.lineTo(c.width,i*s);x.stroke();}
  f.pickups.forEach(p=>{x.fillStyle='#e0b341';x.fillRect(p.x*s+s*0.3,p.y*s+s*0.3,s*0.4,s*0.4);});
  const col=['#5b8def','#c4453c'];
  f.agents.forEach(a=>{
    x.globalAlpha=a.alive?1:0.25;x.fillStyle=col[a.id%2];
    x.beginPath();x.arc(a.x*s+s/2,a.y*s+s/2,s*0.38,0,7);x.fill();
    x.globalAlpha=1;x.fillStyle='#0e1017';x.fillRect(a.x*s+2,a.y*s-2,s-4,4);
    x.fillStyle='#5dd58c';x.fillRect(a.x*s+2,a.y*s-2,(s-4)*Math.max(0,a.hp)/100,4);
  });
}
function play(){let i=0;clearInterval(timer);timer=setInterval(()=>{if(i>=frames.length){clearInterval(timer);return;}draw(frames[i++]);},60);}

$('fight').onclick=async()=>{
  $('fight').disabled=true;$('status').textContent='Authoring rulesets & running the bout...';
  try{
    const body={arena:'gladiator',seed:+$('seed').value,fighters:[
      {nickname:'A',provider:$('pA').value,model:$('mA').value},
      {nickname:'B',provider:$('pB').value,model:$('mB').value}]};
    const r=await j('/matches',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
    frames=r.frames;play();
    $('rsA').textContent=JSON.stringify(r.fighters[0].ruleset,null,1);
    $('rsB').textContent=JSON.stringify(r.fighters[1].ruleset,null,1);
    const w=r.winner?('<span class="win">Winner: '+r.winner+'</span>'):'<b>Draw</b>';
    $('result').innerHTML=w+' &middot; '+r.reason+' &middot; <span class="muted">seed '+r.seed+'</span>';
    $('status').textContent='';
  }catch(e){$('status').textContent='Error: '+e.message;}
  $('fight').disabled=false;
};
loadProviders();
</script></body></html>"""
