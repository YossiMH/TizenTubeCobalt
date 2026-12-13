/* Unit test only. Use anonymous pipes, never the Onn or a real input device. */
#define main input_guard_program_main
#include "../onn_input_guard.c"
#undef main
#include <assert.h>

static int calls;
static int output;
static int acquire(void) { ++calls; return output; }
static int unavailable(void) { ++calls; return -1; }
static Runtime base(int watcher) {
    Runtime r;
    memset(&r, 0, sizeof(r));
    r.mode = MODE_CONTROLLED;
    r.topology_phase = TOPOLOGY_WATCHING;
    r.topology_fd = watcher;
    r.discovery_phase = DISCOVERY_COMPLETE;
    r.bridge_fd = -1;
    return r;
}

int main(void) {
    int bridge[2], observer[2];
    assert(pipe2(bridge, O_NONBLOCK) == 0 && pipe2(observer, O_NONBLOCK) == 0);
    output = bridge[1];
    Runtime r = base(observer[0]);
    r.mode = MODE_OBSERVE;
    warm_volume_bridge(&r, acquire);
    r.mode = MODE_CONTROLLED;
    r.phase = RUN_STOP;
    warm_volume_bridge(&r, acquire);
    r.phase = RUN_CONTINUE;
    r.discovery_phase = DISCOVERY_INITIAL;
    warm_volume_bridge(&r, acquire);
    r.discovery_phase = DISCOVERY_COMPLETE;
    r.topology_phase = TOPOLOGY_LOST;
    warm_volume_bridge(&r, acquire);
    r.topology_phase = TOPOLOGY_WATCHING;
    r.lease.phase = LEASE_ARMED;
    warm_volume_bridge(&r, acquire);
    assert(!calls);
    r = base(observer[0]);
    warm_volume_bridge(&r, unavailable);
    assert(calls == 1 && r.bridge_fd == -1 && r.bridge_phase == BRIDGE_ABSENT);
    assert(r.phase == RUN_CONTINUE && r.lease.phase == LEASE_DISARMED);
    warm_volume_bridge(&r, acquire);
    assert(calls == 1);

    r = base(observer[0]);
    warm_volume_bridge(&r, acquire);
    assert(calls == 2 && r.bridge_fd == output && r.bridge_phase == BRIDGE_STARTING);
    warm_volume_bridge(&r, acquire);
    assert(calls == 2);
    r.devices[0].phase = SLOT_OPEN;
    r.devices[0].source = SOURCE_PHYSICAL;
    r.devices[0].fd = observer[0];
    for (int i = 0; i <= 100; ++i) {
        check_volume_deadline(&r, r.bridge_created_ms + 50 * i);
        try_grabs(&r);
        assert(r.phase == RUN_CONTINUE && r.lease.phase == LEASE_DISARMED);
        assert(r.devices[0].grab == GRAB_INACTIVE && r.bridge_phase == BRIDGE_STARTING);
    }
    r.bridge_phase = BRIDGE_READY;  /* Ready by itself is never a lease. */
    try_grabs(&r);
    assert(r.phase == RUN_CONTINUE && r.devices[0].grab == GRAB_INACTIVE);
    assert(r.lease.phase == LEASE_DISARMED && r.output_length == 0);
    char c;
    assert(read(bridge[0], &c, 1) == -1 && errno == EAGAIN);
    r.bridge_phase = BRIDGE_STARTING;
    check_volume_deadline(&r, r.bridge_created_ms + 5001);
    assert(r.phase == RUN_CONTINUE && r.bridge_phase == BRIDGE_ABSENT);
    assert(r.bridge_fd == -1 && read(bridge[0], &c, 1) == 0);
    assert(close(bridge[0]) == 0);
    warm_volume_bridge(&r, acquire);
    assert(calls == 2);

    /* A late add/remove has no current owned identity. The real inotify watch
     * must stay live and report a gap instead of exempting the reused node. */
    char directory[] = "./volume-warm-XXXXXX";
    assert(mkdtemp(directory) != NULL);
    Runtime watcher = base(-1);
    assert(watch_topology(&watcher, directory) == 0);
    watcher.discovery_phase = DISCOVERY_COMPLETE;
    assert(pipe2(bridge, O_NONBLOCK) == 0);
    output = bridge[1];
    warm_volume_bridge(&watcher, acquire);
    assert(watcher.bridge_phase == BRIDGE_STARTING);
    check_volume_deadline(&watcher, watcher.bridge_ready_by_ms + 1);
    assert(watcher.bridge_fd == -1 && !own_bridge_node(&watcher, 18));
    assert(close(bridge[0]) == 0);
    char node[128];
    assert(snprintf(node, sizeof(node), "%s/event18", directory) < (int)sizeof(node));
    int delayed = open(node, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    assert(delayed >= 0 && close(delayed) == 0 && unlink(node) == 0);
    apply_command(&watcher, "DRAIN 502");
    assert(watcher.topology_phase == TOPOLOGY_WATCHING && watcher.phase == RUN_CONTINUE);
    assert(watcher.topology_generation > 0);
    assert(close(watcher.topology_fd) == 0 && rmdir(directory) == 0);

    /* An ordinary active-session failure is still terminal. Teardown frees
     * exactly the bridge descriptor, not the watcher or unrelated inputs. */
    assert(pipe2(bridge, O_NONBLOCK) == 0);
    output = bridge[1];
    r = base(observer[0]);
    warm_volume_bridge(&r, acquire);
    r.topology_phase = TOPOLOGY_UNWATCHED; /* use the parser with no hardware */
    r.bridge_created_ms -= 4999;
    r.bridge_ready_by_ms -= 4999;
    int64_t created = r.bridge_created_ms;
    int64_t before = clock_ms(CLOCK_BOOTTIME);
    char line[96];
    assert(snprintf(line, sizeof(line), "ARM 9000 %" PRId64,
                    clock_ms(CLOCK_REALTIME) + 50000) < (int)sizeof(line));
    apply_command(&r, line);
    assert(r.lease.phase == LEASE_ARMED && r.bridge_ready_by_ms >= before + 5000);
    assert(r.bridge_created_ms == created && r.lease.heartbeat_deadline_ms <= clock_ms(CLOCK_BOOTTIME) + 9000);
    int64_t deadline = r.bridge_ready_by_ms;
    check_volume_deadline(&r, before + 2);
    assert(r.phase == RUN_CONTINUE);
    assert(poll(NULL, 0, 2) == 0);
    apply_command(&r, line);
    assert(r.bridge_ready_by_ms == deadline && r.bridge_created_ms == created);
    check_volume_deadline(&r, deadline + 1);
    assert(r.phase == RUN_STOP && r.result == 34 && r.output_length > 0);
    bridge_destroy(&r);
    assert(read(bridge[0], &c, 1) == 0);
    assert(close(bridge[0]) == 0);
    assert(write(observer[1], "x", 1) == 1);
    assert(read(observer[0], &c, 1) == 1 && c == 'x');
    assert(close(observer[0]) == 0 && close(observer[1]) == 0);
    puts("PASS: controlled passive preparation; no grabs, writes or lease; bounded failure and teardown");
    return 0;
}
