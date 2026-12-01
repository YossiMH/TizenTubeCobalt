/* Exercise the real command parser, input reader, poll, and output writer.
 * Anonymous pipes carry Linux input_event records; no /dev/input writes,
 * mocks, fake syscall implementations, or real device grabs are used. */
#define main input_guard_program_main
#include "../onn_input_guard.c"
#undef main
#include <assert.h>

static char topology_directory[256];

static Runtime fresh_runtime(void) {
    Runtime r;
    memset(&r, 0, sizeof(r));
    r.bridge_fd = -1;
    r.signal_fd = -1;
    r.lock_fd = -1;
    r.topology_fd = -1;
    r.mode = MODE_CONTROLLED;
    assert(watch_topology(&r, topology_directory) == 0);
    /* The empty fixture directory is the completed initial device snapshot. */
    r.discovery_phase = DISCOVERY_COMPLETE;
    return r;
}

static int add_pipe(Runtime *r, unsigned slot, InputSource source) {
    int fds[2];
    assert(pipe2(fds, O_NONBLOCK | O_CLOEXEC) == 0);
    Device *d = &r->devices[slot];
    d->phase = SLOT_OPEN;
    d->fd = fds[0];
    d->input_id = slot + 40;
    d->source = source;
    (void)snprintf(d->name, sizeof(d->name), "%s",
                   source == SOURCE_PHONE ? "virtual-remote" : "unclassified-test-source");
    return fds[1];
}

static void enqueue(int fd, uint16_t type, uint16_t code, int value) {
    struct input_event event;
    memset(&event, 0, sizeof(event));
    event.type = type;
    event.code = code;
    event.value = value;
    assert(write(fd, &event, sizeof(event)) == (ssize_t)sizeof(event));
}

/* Read emitted JSON through an actual stdout pipe, including flush_output. */
static void output(Runtime *r, char *text) {
    int fds[2];
    assert(pipe2(fds, O_NONBLOCK | O_CLOEXEC) == 0);
    int saved_stdout = dup(STDOUT_FILENO);
    assert(saved_stdout >= 0);
    assert(dup2(fds[1], STDOUT_FILENO) >= 0);
    flush_output(r);
    assert(dup2(saved_stdout, STDOUT_FILENO) >= 0);
    assert(close(saved_stdout) == 0);
    assert(close(fds[1]) == 0);
    assert(r->output_length == 0);
    size_t used = 0;
    ssize_t count;
    while ((count = read(fds[0], text + used, OUTPUT_SIZE - used)) > 0) {
        used += (size_t)count;
        assert(used < OUTPUT_SIZE);
    }
    assert(count == 0);
    text[used] = '\0';
    assert(close(fds[0]) == 0);
}

static void close_readers(Runtime *r) {
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        if (r->devices[i].phase == SLOT_OPEN) {
            assert(close(r->devices[i].fd) == 0);
            r->devices[i].phase = SLOT_EMPTY;
        }
    }
    if (r->topology_fd >= 0) {
        assert(close(r->topology_fd) == 0);
        r->topology_fd = -1;
    }
}

static void test_transient_phone_node_prevents_clear_barrier(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    char path[256];
    assert(snprintf(path, sizeof(path), "%s/event18", topology_directory) < (int)sizeof(path));
    int transient = open(path, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    assert(transient >= 0);
    assert(close(transient) == 0);
    assert(unlink(path) == 0);
    /* The directory snapshot is identical, but the kernel retains the lost
     * connection's create/delete history. The real DRAIN must consume it. */
    apply_command(&r, "DRAIN 121");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.topology_phase == TOPOLOGY_WATCHING && r.phase == RUN_CONTINUE);
    assert(r.topology_generation == 1);
    assert(strstr(text, "\"kind\":\"recovery_suspended\""));
    assert(strstr(text, "\"result\":\"clear\"") == NULL);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_lifecycle_gap_precedes_status_and_preserves_finite_grab(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    int physical_writer = add_pipe(&r, 1, SOURCE_PHYSICAL);
    r.devices[1].grab = GRAB_ACTIVE;
    r.lease = lease_arm((Lease){0}, clock_ms(CLOCK_BOOTTIME), clock_ms(CLOCK_REALTIME),
                        12000, clock_ms(CLOCK_REALTIME) + 30000);
    Lease original = r.lease;
    char path[256];
    assert(snprintf(path, sizeof(path), "%s/event19", topology_directory) < (int)sizeof(path));
    int transient = open(path, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    assert(transient >= 0);
    assert(close(transient) == 0);
    assert(unlink(path) == 0);
    apply_command(&r, "STATUS");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.topology_phase == TOPOLOGY_WATCHING && r.phase == RUN_CONTINUE);
    const char *gap = strstr(text, "\"kind\":\"recovery_suspended\"");
    const char *status = strstr(text, "\"kind\":\"status\"");
    assert(gap && status && gap < status);
    assert(strstr(text, "\"input_watch\":\"healthy\""));
    assert(strstr(text, "\"phone_inputs\":[40]"));
    assert(strstr(text, "\"kind\":\"released\"") == NULL);
    assert(r.devices[1].grab == GRAB_ACTIVE);
    assert(memcmp(&r.lease, &original, sizeof(original)) == 0);
    assert(lease_tick(r.lease, original.heartbeat_deadline_ms,
                      original.session_epoch_ms - 1).phase == LEASE_DISARMED);
    assert(close(writer) == 0);
    assert(close(physical_writer) == 0);
    close_readers(&r);
}

static void test_unrelated_directory_entry_preserves_proof(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    char path[256];
    assert(snprintf(path, sizeof(path), "%s/non-input-file", topology_directory) < (int)sizeof(path));
    int entry = open(path, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    assert(entry >= 0);
    assert(close(entry) == 0);
    assert(unlink(path) == 0);
    apply_command(&r, "DRAIN 122");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.topology_phase == TOPOLOGY_WATCHING && r.phase == RUN_CONTINUE);
    assert(strstr(text, "\"nonce\":122,\"result\":\"clear\""));
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_removed_watch_denies_barrier(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    assert(rmdir(topology_directory) == 0);
    apply_command(&r, "DRAIN 123");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.topology_phase == TOPOLOGY_LOST && r.phase == RUN_STOP);
    assert(strstr(text, "\"reason\":\"watch_history_lost\""));
    assert(strstr(text, "\"result\":\"clear\"") == NULL);
    assert(close(writer) == 0);
    close_readers(&r);
    assert(mkdir(topology_directory, 0700) == 0);
}

static void test_known_phone_removal_preserves_other_phone_and_physical_grab(void) {
    char path[256];
    assert(snprintf(path, sizeof(path), "%s/event40", topology_directory) < (int)sizeof(path));
    int node = open(path, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    assert(node >= 0 && close(node) == 0);
    Runtime r = fresh_runtime();
    int phone_writer = add_pipe(&r, 0, SOURCE_PHONE);
    int second_writer = add_pipe(&r, 1, SOURCE_PHONE);
    int physical_writer = add_pipe(&r, 2, SOURCE_PHYSICAL);
    r.devices[2].grab = GRAB_ACTIVE;
    r.lease = lease_arm((Lease){0}, clock_ms(CLOCK_BOOTTIME), clock_ms(CLOCK_REALTIME),
                        12000, clock_ms(CLOCK_REALTIME) + 30000);
    Lease original = r.lease;
    remember_topology_node(&r, 40, SOURCE_PHONE);
    enqueue(phone_writer, EV_KEY, KEY_POWER, 1);
    assert(unlink(path) == 0);
    apply_command(&r, "DRAIN 124");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    const char *gap = strstr(text, "\"reason\":\"phone_device_removed\"");
    const char *key = strstr(text, "\"code\":116,\"value\":1");
    const char *drain = strstr(text, "\"nonce\":124,\"result\":\"unavailable\"");
    assert(gap && key && drain && gap < key && key < drain);
    assert(r.phase == RUN_CONTINUE && r.topology_generation == 1);
    assert(r.devices[2].grab == GRAB_ACTIVE && memcmp(&r.lease, &original, sizeof(original)) == 0);
    assert(strstr(text, "\"kind\":\"released\"") == NULL);
    assert(close(phone_writer) == 0 && close(second_writer) == 0 && close(physical_writer) == 0);
    close_readers(&r);
}

static void test_no_phone_has_a_valid_continuously_watched_empty_barrier(void) {
    Runtime r = fresh_runtime();
    apply_command(&r, "STATUS");
    apply_command(&r, "DRAIN 125");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "\"input_watch\":\"healthy\""));
    assert(strstr(text, "\"phone_inputs\":[]"));
    assert(strstr(text, "\"nonce\":125,\"result\":\"clear\""));
    assert(r.phase == RUN_CONTINUE);
    close_readers(&r);
}

static void test_empty_barrier_requires_completed_discovery(void) {
    Runtime r = fresh_runtime();
    r.discovery_phase = DISCOVERY_INITIAL;
    apply_command(&r, "STATUS");
    apply_command(&r, "DRAIN 127");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "\"topology\":\"pending\""));
    assert(strstr(text, "\"nonce\":127,\"result\":\"unavailable\""));
    close_readers(&r);
}

static void test_initial_snapshot_retains_unreadable_or_unclassified_nodes(void) {
    /* Both nodes predate the watch, so no create event can save an incomplete
     * initial inventory. One opens but lacks evdev identity; one cannot open. */
    char unclassified[256], unreadable[256];
    assert(snprintf(unclassified, sizeof(unclassified), "%s/event212", topology_directory)
            < (int)sizeof(unclassified));
    assert(snprintf(unreadable, sizeof(unreadable), "%s/event213", topology_directory)
            < (int)sizeof(unreadable));
    int node = open(unclassified, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
    assert(node >= 0 && close(node) == 0);
    assert(symlink("nonexistent-input", unreadable) == 0);
    Runtime r = fresh_runtime();
    r.discovery_phase = DISCOVERY_INITIAL;
    discover(&r);
    assert(r.phase == RUN_CONTINUE);
    assert(r.discovery_phase == DISCOVERY_COMPLETE);
    assert(r.topology_pending_count == 2 && r.topology_phase == TOPOLOGY_PENDING);
    /* Repeated snapshots cannot duplicate pending records or erase the gap. */
    discover(&r);
    assert(r.topology_pending_count == 2);
    apply_command(&r, "STATUS");
    apply_command(&r, "DRAIN 130");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "\"topology\":\"pending\""));
    assert(strstr(text, "\"nonce\":130,\"result\":\"unavailable\""));
    assert(strstr(text, "\"result\":\"clear\"") == NULL);
    assert(r.topology_pending_count == 2 && r.topology_generation == 2);
    assert(unlink(unclassified) == 0 && unlink(unreadable) == 0);
    close_readers(&r);
}

static void test_actual_empty_initial_snapshot_can_complete(void) {
    Runtime r = fresh_runtime();
    r.discovery_phase = DISCOVERY_INITIAL;
    discover(&r);
    assert(r.phase == RUN_CONTINUE && r.discovery_phase == DISCOVERY_COMPLETE);
    apply_command(&r, "DRAIN 131");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "\"nonce\":131,\"result\":\"clear\""));
    close_readers(&r);
}

static void test_new_phone_cannot_look_like_an_empty_parent_stream(void) {
    Runtime r = fresh_runtime();
    remember_topology_node(&r, 40, SOURCE_PHONE);
    apply_command(&r, "DRAIN 128");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "\"nonce\":128,\"result\":\"unavailable\""));
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    enqueue(writer, EV_KEY, KEY_POWER, 1);
    apply_command(&r, "DRAIN 129");
    output(&r, text);
    const char *power = strstr(text, "\"code\":116,\"value\":1");
    const char *marker = strstr(text, "\"nonce\":129,\"result\":\"clear\"");
    assert(power && marker && power < marker);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_broken_reader_is_hard_failure(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    int broken = r.devices[0].fd;
    assert(close(broken) == 0);
    read_device(&r, 0);
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.phase == RUN_STOP && r.result == 39);
    assert(strstr(text, "\"operation\":\"input_read\""));
    assert(strstr(text, "\"kind\":\"recovery_suspended\"") == NULL);
    r.devices[0].phase = SLOT_EMPTY;
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_pending_identity_suspends_before_retry_without_lease_change(void) {
    Runtime r = fresh_runtime();
    r.topology_pending[0] = (PendingNode){230, GAP_NOT_REPORTED};
    r.topology_pending_count = 1;
    r.lease = lease_arm((Lease){0}, clock_ms(CLOCK_BOOTTIME), clock_ms(CLOCK_REALTIME),
                        12000, clock_ms(CLOCK_REALTIME) + 30000);
    Lease original = r.lease;
    resolve_topology(&r);  /* Real open() observes the not-yet-readable node. */
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.phase == RUN_CONTINUE && r.topology_phase == TOPOLOGY_PENDING);
    assert(r.topology_generation == 1 && r.topology_pending_count == 1);
    assert(strstr(text, "\"reason\":\"input_node_unclassified\""));
    assert(memcmp(&r.lease, &original, sizeof(original)) == 0);
    resolve_topology(&r);
    output(&r, text);
    assert(r.topology_generation == 1 && text[0] == '\0');
    apply_command(&r, "STATUS");
    output(&r, text);
    assert(strstr(text, "\"topology\":\"pending\""));
    assert(strstr(text, "\"input_watch\":\"healthy\""));
    apply_command(&r, "DRAIN 126");
    output(&r, text);
    assert(r.topology_pending_count == 1 && r.topology_phase == TOPOLOGY_PENDING);
    assert(strstr(text, "\"result\":\"unavailable\""));
    close_readers(&r);
}

static void test_owned_volume_bridge_sysfs_binding_is_exact(void) {
    assert(own_bridge_link_matches("input12", 9, "../../devices/virtual/input/input12/event9"));
    assert(!own_bridge_link_matches("input13", 9, "../../devices/virtual/input/input12/event9"));
    assert(!own_bridge_link_matches("input12", 10, "../../devices/virtual/input/input12/event9"));
    assert(!own_bridge_link_matches("input12", 9, "../../devices/virtual/input/input12/event9/extra"));
    assert(!own_bridge_link_matches("input12", 9, "../../devices/platform/input/input12/event9"));
    assert(!own_bridge_link_matches("input12/../input13", 9, "../../devices/virtual/input/input13/event9"));
    assert(!own_bridge_link_matches("input012", 9, "../../devices/virtual/input/input012/event9"));
    Runtime r = fresh_runtime();
    assert(!own_bridge_node(&r, 9));  /* No still-owned uinput fd, no exemption. */
    close_readers(&r);
}

static void test_queued_power_precedes_marker(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, classify_device("virtual-remote", 6, 0x18d1, 0x0100));
    enqueue(writer, EV_KEY, KEY_POWER, 1);
    enqueue(writer, EV_SYN, SYN_REPORT, 0);
    enqueue(writer, EV_KEY, KEY_POWER, 0);
    enqueue(writer, EV_SYN, SYN_REPORT, 0);
    apply_command(&r, "STATUS");
    apply_command(&r, "DRAIN 42");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    const char *status = strstr(text, "\"kind\":\"status\"");
    const char *down = strstr(text, "\"code\":116,\"value\":1,\"action\":\"observed\"");
    const char *up = strstr(text, "\"code\":116,\"value\":0,\"action\":\"observed\"");
    const char *marker = strstr(text, "{\"kind\":\"drain\",\"nonce\":42,\"result\":\"clear\",\"topology_generation\":0}");
    assert(status && down && up && marker);
    assert(status < down && down < up && up < marker);
    assert(strstr(marker + 1, "\"kind\":\"key\"") == NULL);
    assert(r.phase == RUN_CONTINUE);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_empty_phone_is_clear(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 7, SOURCE_PHONE);
    apply_command(&r, "DRAIN 2147483647");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strcmp(text, "{\"kind\":\"drain\",\"nonce\":2147483647,\"result\":\"clear\",\"topology_generation\":0}\n") == 0);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_backlog_is_busy_until_next_barrier(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    for (unsigned i = 0; i < 128; ++i) enqueue(writer, EV_SYN, SYN_REPORT, 0);
    enqueue(writer, EV_KEY, KEY_POWER, 1);
    apply_command(&r, "DRAIN 51");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strcmp(text, "{\"kind\":\"drain\",\"nonce\":51,\"result\":\"busy\",\"topology_generation\":0}\n") == 0);
    apply_command(&r, "DRAIN 52");
    output(&r, text);
    const char *power = strstr(text, "\"code\":116,\"value\":1");
    const char *marker = strstr(text, "{\"kind\":\"drain\",\"nonce\":52,\"result\":\"clear\",\"topology_generation\":0}");
    assert(power && marker && power < marker);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_every_phone_is_drained(void) {
    Runtime r = fresh_runtime();
    int first = add_pipe(&r, 0, SOURCE_PHONE);
    int last = add_pipe(&r, MAX_DEVICES - 1, SOURCE_PHONE);
    enqueue(first, EV_KEY, KEY_DOWN, 1);
    enqueue(last, EV_KEY, KEY_POWER, 1);
    apply_command(&r, "DRAIN 60");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    const char *navigation = strstr(text, "\"code\":108,\"value\":1");
    const char *power = strstr(text, "\"code\":116,\"value\":1");
    const char *marker = strstr(text, "{\"kind\":\"drain\",\"nonce\":60,\"result\":\"clear\",\"topology_generation\":0}");
    assert(navigation && power && marker && navigation < marker && power < marker);
    assert(close(first) == 0);
    assert(close(last) == 0);
    close_readers(&r);
}

static void test_unclassified_source_never_becomes_phone_input(void) {
    Runtime r = fresh_runtime();
    InputSource source = classify_device("virtual-remote", 6, 0x18d1, 0x0101);
    assert(source == SOURCE_OTHER);
    int writer = add_pipe(&r, 0, source);
    enqueue(writer, EV_KEY, KEY_POWER, 1);
    apply_command(&r, "DRAIN 70");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strcmp(text, "{\"kind\":\"drain\",\"nonce\":70,\"result\":\"clear\",\"topology_generation\":0}\n") == 0);
    struct input_event event;
    assert(read(r.devices[0].fd, &event, sizeof(event)) == (ssize_t)sizeof(event));
    assert(event.code == KEY_POWER);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_assistant_input_never_supplies_phone_proof(void) {
    Runtime r = fresh_runtime();
    InputSource source = classify_device("virtual-search", 6, 0x18d1, 0x0100);
    assert(source == SOURCE_ASSISTANT && should_grab_source(source));
    int writer = add_pipe(&r, 0, source);
    r.devices[0].grab = GRAB_ACTIVE;
    enqueue(writer, EV_KEY, KEY_POWER, 1);
    apply_command(&r, "DRAIN 71");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "\"result\":\"clear\""));
    assert(strstr(text, "\"kind\":\"key\"") == NULL);
    /* The ordinary reader blocks this source; it does not become a parent key. */
    read_device(&r, 0);
    output(&r, text);
    assert(strstr(text, "\"source\":\"assistant\""));
    assert(strstr(text, "\"code\":116,\"value\":1,\"action\":\"blocked\""));
    assert(strstr(text, "\"source\":\"phone\"") == NULL);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_disconnected_phone_denies_even_with_other_phone(void) {
    Runtime r = fresh_runtime();
    int first = add_pipe(&r, 0, SOURCE_PHONE);
    int second = add_pipe(&r, 1, SOURCE_PHONE);
    enqueue(first, EV_KEY, KEY_POWER, 1);
    assert(close(first) == 0);
    apply_command(&r, "DRAIN 80");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    const char *power = strstr(text, "\"code\":116,\"value\":1");
    const char *marker = strstr(text, "{\"kind\":\"drain\",\"nonce\":80,\"result\":\"unavailable\",\"topology_generation\":1}");
    assert(power && marker && power < marker);
    assert(r.devices[0].phase == SLOT_EMPTY);
    assert(close(second) == 0);
    close_readers(&r);
}

static void test_hangup_at_batch_limit_is_unavailable(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    for (unsigned i = 0; i < 128; ++i) enqueue(writer, EV_SYN, SYN_REPORT, 0);
    assert(close(writer) == 0);
    apply_command(&r, "DRAIN 90");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(strstr(text, "{\"kind\":\"drain\",\"nonce\":90,\"result\":\"unavailable\",\"topology_generation\":0}"));
    close_readers(&r);
}

static void test_input_loss_never_emits_clear(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    enqueue(writer, EV_SYN, SYN_DROPPED, 0);
    apply_command(&r, "DRAIN 100");
    char text[OUTPUT_SIZE + 1];
    output(&r, text);
    assert(r.phase == RUN_STOP && r.result == 26);
    assert(strstr(text, "\"operation\":\"input_overflow\""));
    assert(strstr(text, "\"result\":\"clear\"") == NULL);
    assert(close(writer) == 0);
    close_readers(&r);
}

static void test_closed_poll_slot_does_not_consume_controller_stdin(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, SOURCE_PHONE);
    assert(close(writer) == 0);
    apply_command(&r, "DRAIN 110");
    assert(r.devices[0].phase == SLOT_EMPTY);
    int commands[2];
    assert(pipe2(commands, O_NONBLOCK | O_CLOEXEC) == 0);
    const char command[] = "STATUS\n";
    assert(write(commands[1], command, sizeof(command) - 1) == (ssize_t)sizeof(command) - 1);
    int saved_stdin = dup(STDIN_FILENO);
    assert(saved_stdin >= 0);
    assert(dup2(commands[0], STDIN_FILENO) >= 0);
    /* Simulate the main loop revisiting a ready slot from before DRAIN. */
    read_device(&r, 0);
    assert(dup2(saved_stdin, STDIN_FILENO) >= 0);
    assert(close(saved_stdin) == 0);
    char remaining[sizeof(command)] = {0};
    assert(read(commands[0], remaining, sizeof(remaining)) == (ssize_t)sizeof(command) - 1);
    assert(strcmp(command, remaining) == 0);
    assert(r.phase == RUN_CONTINUE);
    assert(close(commands[0]) == 0);
    assert(close(commands[1]) == 0);
    close_readers(&r);
}

static void test_invalid_nonces_fail_open_without_marker(void) {
    const char *commands[] = {"DRAIN", "DRAIN ", "DRAIN 0", "DRAIN -1", "DRAIN +1",
        "DRAIN 2147483648", "DRAIN 999999999999999999999999999999999", "DRAIN 1 extra",
        "DRAIN 1\"", "DRAIN 1 ", "DRAIN  1"};
    for (size_t i = 0; i < sizeof(commands) / sizeof(commands[0]); ++i) {
        Runtime r = fresh_runtime();
        r.lease.phase = LEASE_ARMED;
        apply_command(&r, commands[i]);
        char text[OUTPUT_SIZE + 1];
        output(&r, text);
        assert(r.lease.phase != LEASE_ARMED);
        assert(strstr(text, "\"reason\":\"invalid_command\""));
        assert(strstr(text, "\"kind\":\"drain\"") == NULL);
        close_readers(&r);
    }
}

/* Cross-language reader integration uses the production protocol functions.
 * Keep a phone event queued until a command drains it, reproducing the real
 * scheduling case where stdin and the phone fd are ready in the same batch. */
static int protocol_stream(void) {
    Runtime r = fresh_runtime();
    int writer = add_pipe(&r, 0, classify_device("virtual-remote", 6, 0x18d1, 0x0100));
    r.devices[0].input_id = 7;
    enqueue(writer, EV_KEY, KEY_POWER, 1);
    enqueue(writer, EV_SYN, SYN_REPORT, 0);
    int flags = fcntl(STDIN_FILENO, F_GETFL);
    assert(flags >= 0 && fcntl(STDIN_FILENO, F_SETFL, flags | O_NONBLOCK) == 0);
    flags = fcntl(STDOUT_FILENO, F_GETFL);
    assert(flags >= 0 && fcntl(STDOUT_FILENO, F_SETFL, flags | O_NONBLOCK) == 0);
    emit(&r, "{\"kind\":\"ready\",\"version\":3,\"mode\":\"controlled\",\"pid\":%ld,\"max_lease_ms\":15000}",
         (long)getpid());
    int64_t deadline = clock_ms(CLOCK_MONOTONIC) + 10000;
    while (r.phase == RUN_CONTINUE && clock_ms(CLOCK_MONOTONIC) < deadline) {
        flush_output(&r);
        struct pollfd commands = {STDIN_FILENO, POLLIN, 0};
        int result = poll(&commands, 1, 1000);
        if (result < 0 && errno != EINTR) { r.result = 90; break; }
        if ((commands.revents & (POLLIN | POLLHUP | POLLERR | POLLNVAL)) != 0)
            read_commands(&r);
    }
    if (r.phase != RUN_STOP && r.result == 0) r.result = 91;
    r.phase = RUN_STOP;
    emit(&r, "{\"kind\":\"stopped\",\"result\":%d}", r.result);
    flush_output(&r);
    assert(close(writer) == 0);
    close_readers(&r);
    return r.result;
}

/* Protocol-4 consumer integration: a real inotify lifecycle change occurs
 * between the baseline STATUS and a later STATUS/DRAIN batch. The replacement
 * stream then contains a positive parent Home key. */
static int topology_protocol_stream(void) {
    Runtime r = fresh_runtime();
    int phone_writer = add_pipe(&r, 0, SOURCE_PHONE);
    int physical_writer = add_pipe(&r, 1, SOURCE_PHYSICAL);
    r.devices[0].input_id = 7;
    r.devices[1].input_id = 8;
    r.devices[1].grab = GRAB_ACTIVE;
    r.lease = lease_arm((Lease){0}, clock_ms(CLOCK_BOOTTIME), clock_ms(CLOCK_REALTIME),
                        12000, clock_ms(CLOCK_REALTIME) + 30000);
    int flags = fcntl(STDIN_FILENO, F_GETFL);
    assert(flags >= 0 && fcntl(STDIN_FILENO, F_SETFL, flags | O_NONBLOCK) == 0);
    flags = fcntl(STDOUT_FILENO, F_GETFL);
    assert(flags >= 0 && fcntl(STDOUT_FILENO, F_SETFL, flags | O_NONBLOCK) == 0);
    emit(&r, "{\"kind\":\"ready\",\"version\":4,\"mode\":\"controlled\",\"pid\":%ld,\"max_lease_ms\":15000}", (long)getpid());
    emit(&r, "{\"kind\":\"device\",\"source\":\"phone\",\"input_id\":7,\"name\":\"virtual-remote\",\"bus\":6,\"vendor\":6353,\"product\":256}");
    emit(&r, "{\"kind\":\"grabbed\",\"source\":\"physical\",\"input_id\":8}");
    unsigned batches = 0;
    int64_t deadline = clock_ms(CLOCK_MONOTONIC) + 10000;
    while (r.phase == RUN_CONTINUE && clock_ms(CLOCK_MONOTONIC) < deadline) {
        flush_output(&r);
        struct pollfd commands = {STDIN_FILENO, POLLIN, 0};
        int result = poll(&commands, 1, 1000);
        if (result < 0 && errno != EINTR) { r.result = 90; break; }
        if ((commands.revents & (POLLIN | POLLHUP | POLLERR | POLLNVAL)) != 0) {
            if (++batches == 2) {
                char path[256];
                assert(snprintf(path, sizeof(path), "%s/event19", topology_directory) < (int)sizeof(path));
                int transient = open(path, O_CREAT | O_EXCL | O_WRONLY | O_CLOEXEC, 0600);
                assert(transient >= 0 && close(transient) == 0 && unlink(path) == 0);
                enqueue(phone_writer, EV_KEY, KEY_HOME, 1);
            }
            read_commands(&r);
        }
    }
    if (r.phase != RUN_STOP && r.result == 0) r.result = 91;
    r.phase = RUN_STOP;
    emit(&r, "{\"kind\":\"stopped\",\"result\":%d}", r.result);
    flush_output(&r);
    assert(close(phone_writer) == 0 && close(physical_writer) == 0);
    close_readers(&r);
    return r.result;
}

int main(int argc, char **argv) {
    const char *temporary = getenv("TMPDIR");
    if (temporary == NULL || temporary[0] == '\0') temporary = "/tmp";
    assert(snprintf(topology_directory, sizeof(topology_directory), "%s/onn-topology-test-XXXXXX", temporary)
            < (int)sizeof(topology_directory));
    assert(mkdtemp(topology_directory) != NULL);
    if (argc == 2 && strcmp(argv[1], "--protocol-stream") == 0) {
        int result = protocol_stream();
        assert(rmdir(topology_directory) == 0);
        return result;
    }
    if (argc == 2 && strcmp(argv[1], "--topology-protocol-stream") == 0) {
        int result = topology_protocol_stream();
        assert(rmdir(topology_directory) == 0);
        return result;
    }
    if (argc != 1) return 2;
    test_queued_power_precedes_marker();
    test_empty_phone_is_clear();
    test_backlog_is_busy_until_next_barrier();
    test_every_phone_is_drained();
    test_unclassified_source_never_becomes_phone_input();
    test_assistant_input_never_supplies_phone_proof();
    test_disconnected_phone_denies_even_with_other_phone();
    test_hangup_at_batch_limit_is_unavailable();
    test_input_loss_never_emits_clear();
    test_closed_poll_slot_does_not_consume_controller_stdin();
    test_invalid_nonces_fail_open_without_marker();
    test_transient_phone_node_prevents_clear_barrier();
    test_lifecycle_gap_precedes_status_and_preserves_finite_grab();
    test_unrelated_directory_entry_preserves_proof();
    test_removed_watch_denies_barrier();
    test_known_phone_removal_preserves_other_phone_and_physical_grab();
    test_no_phone_has_a_valid_continuously_watched_empty_barrier();
    test_empty_barrier_requires_completed_discovery();
    test_initial_snapshot_retains_unreadable_or_unclassified_nodes();
    test_actual_empty_initial_snapshot_can_complete();
    test_new_phone_cannot_look_like_an_empty_parent_stream();
    test_broken_reader_is_hard_failure();
    test_pending_identity_suspends_before_retry_without_lease_change();
    test_owned_volume_bridge_sysfs_binding_is_exact();
    assert(rmdir(topology_directory) == 0);
    puts("PASS: real-pipe DRAIN ordering; phone lifecycle suspends recovery while finite physical protection survives; genuine watch/input loss releases");
    return 0;
}

