from pathlib import Path

p = Path("x.js")
s = p.read_text(encoding="utf-8")
old = "P.play=function(){var d=mediaDecision(routeVideoId());if(d==='open')return OP.apply(this,arguments);"
new = "P.play=function(){var v=routeVideoId();if(!v)return Promise.resolve();var d=mediaDecision(v);if(d==='open')return OP.apply(this,arguments);"
if s.count(old) != 1:
    raise SystemExit(f"expected one play wrapper marker, got {s.count(old)}")
p.write_text(s.replace(old, new), encoding="utf-8")

t=Path("tools/tizentube_allowed_only_test.js")
s=t.read_text(encoding="utf-8")
old="     constructor() { this._src = ''; }\n      get src() { return this._src; }\n      set src(value) { this._src = String(value); }\n      load() {}\n      play() { return Promise.resolve('played'); }"
new="     constructor() { this._src = ''; this._plays = 0; }\n      get src() { return this._src; }\n      set src(value) { this._src = String(value); }\n      load() {}\n      play() { this._plays += 1; return Promise.resolve('played'); }"
if s.count(old) != 1:
    raise SystemExit("HostMediaElement marker not found exactly once")
s=s.replace(old,new)
old="       await checkAsync('empty player route still refuses play()', async () => {\n          let error = null;\n          try { await setupEl.play(); } catch (e) { error = e; }\n          assert.ok(error, 'play() must still be refused without an authorized video route');\n          assert.strictEqual(error.message, mod.BLOCK_REASON);\n        });"
new="       await checkAsync('empty player route acknowledges play() without native playback', async () => {\n          const result = await setupEl.play();\n          assert.strictEqual(result, undefined, 'empty-route play() should be a no-op');\n          assert.strictEqual(setupEl._plays, 0, 'native playback must not start without a verified video route');\n        });"
if s.count(old) != 1:
    raise SystemExit("empty play test marker not found exactly once")
t.write_text(s.replace(old,new), encoding="utf-8")
