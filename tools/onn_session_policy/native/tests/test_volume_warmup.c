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

    /* An ordinary active-session failure is still terminal. Teardown frees
     * exactly the bridge descriptor, not the watcher or unrelated inputs. */
    assert(pipe2(bridge, O_NONBLOCK) == 0);
    output = bridge[1];
    r = base(observer[0]);
    warm_volume_bridge(&r, acquire);
    r.lease.phase = LEASE_ARMED;
    check_volume_deadline(&r, r.bridge_created_ms + 5001);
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
