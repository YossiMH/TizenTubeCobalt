from pathlib import Path
p = Path("tools/tizentube_allowed_only_test.js")
s = p.read_text(encoding="utf-8")
anchor = """        check('one concise blocked event names the refused route video id', () => {
          assert.ok(logs.indexOf('[allowed-only] media blocked FZpaYeCQO00') >= 0,
            'expected block event in ' + JSON.stringify(logs));
        });

"""
insert = """        check('one concise blocked event names the refused route video id', () => {
          assert.ok(logs.indexOf('[allowed-only] media blocked FZpaYeCQO00') >= 0,
            'expected block event in ' + JSON.stringify(logs));
        });

        resetSignedInReady();
        setWatchRoute('https://www.youtube.com/tv#/');
        const setupEl = new HostMediaElement();
        check('empty player route allows media setup without allowing playback', () => {
          const blobUrl = URL.createObjectURL(new Blob(['setup']));
          setupEl.src = blobUrl;
          assert.strictEqual(setupEl.src, blobUrl);
          setupEl.load();
        });
        await checkAsync('empty player route still refuses play()', async () => {
          let error = null;
          try { await setupEl.play(); } catch (e) { error = e; }
          assert.ok(error, 'play() must still be refused without an authorized video route');
          assert.strictEqual(error.message, mod.BLOCK_REASON);
        });

"""
if anchor not in s:
    raise SystemExit("anchor not found")
p.write_text(s.replace(anchor, insert, 1), encoding="utf-8")
