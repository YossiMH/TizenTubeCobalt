from pathlib import Path
import re
p=Path('tools/tizentube_boot_recovery_test.js')
s=p.read_text()
pat=r"async function testPartialEmptyEndpointFailureStillRetries\(\) \{.*?\n\}\n\n\nasync function testPartialFailureRetriesUntilLikedFeedLoads"
rep="""async function testOptionalGuideFailureDoesNotBlockStartup() {
  reset();
  const { srv, port } = await startServer(endpointFailureHandler('guide'));
  try {
    const result = await mod.bootWithRetry({
      apiBase: 'http://127.0.0.1:' + port,
      maxAttempts: 3,
      baseDelayMs: 5,
    });
    assert.strictEqual(result.ok, true, 'optional guide failure must not delay liked/subscription startup authority');
    assert.strictEqual(mod.state.ready, true, 'liked and subscription feeds are sufficient startup authority');
    assert.strictEqual(mod.state.retries, 0, 'optional guide work cannot consume the startup retry budget');
  } finally {
    await closeServer(srv);
  }
}


async function testPartialFailureRetriesUntilLikedFeedLoads"""
s2,n=re.subn(pat,rep,s,flags=re.S)
if n!=1: raise SystemExit(f'replaced {n}')
p.write_text(s2)
print('updated')
