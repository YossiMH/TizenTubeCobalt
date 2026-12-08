from pathlib import Path
p=Path(r".\tools\tizentube_allowed_only_test.js")
s=p.read_text(encoding="utf-8-sig")
old = """        resetSignedInReady();
        mod.state.liked.add('likedAuthPlay');
        setWatchRoute('https://www.youtube.com/watch?v=likedAuthPlay');
        const likedEl = new HostMediaElement();
        await checkAsync('authorized liked video passes the full media lifecycle through', async () => {
          const blobUrl = URL.createObjectURL(new Blob(['ok']));
          assert.strictEqual(blobUrl.indexOf('blob:'), 0, 'liked blob creation must pass through');
          likedEl.src = blobUrl;
          assert.strictEqual(likedEl.src, blobUrl);
          likedEl.load();
          assert.strictEqual(await likedEl.play(), 'played');
        });"""
new = """        resetSignedInReady();
        mod.state.liked.add('likedAuthPlay');
        setWatchRoute('https://www.youtube.com/watch?v=likedAuthPlay');
        const likedEl = new HostMediaElement();
        const morningPosts = [];
        const savedTimeoutForMorningAck = globalThis.setTimeout;
        mod.state.fetch0 = async (url, init) => {
          morningPosts.push({ url: String(url), body: String(init && init.body || '') });
          return { ok: true };
        };
        globalThis.setTimeout = () => 0;
        await checkAsync('authorized liked video passes the full media lifecycle through', async () => {
          const blobUrl = URL.createObjectURL(new Blob(['ok']));
          assert.strictEqual(blobUrl.indexOf('blob:'), 0, 'liked blob creation must pass through');
          likedEl.src = blobUrl;
          assert.strictEqual(likedEl.src, blobUrl);
          likedEl.load();
          assert.strictEqual(await likedEl.play(), 'played');
          await Promise.resolve();
          assert.ok(morningPosts.some((post) =>
            post.url.includes('localhost:8012/apps/YouTube') &&
            post.body.includes('ms_playing=likedAuthPlay') &&
            post.body.includes('ms_playing_at=')),
            'successful authorized playback must publish a Morning Sesame playback acknowledgement');
        });
        globalThis.setTimeout = savedTimeoutForMorningAck;"""
if old not in s:
    raise SystemExit("liked playback test marker not found")
p.write_text(s.replace(old,new,1), encoding="utf-8")
print("patched test")
