/* Exercise the production acquisition/release loops and key reader. Real pipes
 * carry input and volume records; only evdev ioctl is replaced by a recording
 * boundary, so the test does not require /dev/input privileges on a host. */
#define _GNU_SOURCE
#include <sys/ioctl.h>

/* Parse the platform declarations before replacing production calls. Bionic
 * declares an int request and may add an overload; Linux hosts use unsigned
 * long. Rewriting those declarations would create a conflicting test symbol. */
#if defined(__BIONIC__)
typedef int RecordingIoctlRequest;
#else
typedef unsigned long RecordingIoctlRequest;
#endif
static int recording_ioctl(int fd, RecordingIoctlRequest request, ...);

#define main input_guard_program_main
#undef ioctl
#define RECORD_IOCTL_2(fd, request) recording_ioctl((fd), (RecordingIoctlRequest)(request))
#define RECORD_IOCTL_3(fd, request, argument) recording_ioctl((fd), (RecordingIoctlRequest)(request), (argument))
#define RECORD_IOCTL_SELECT(first, second, third, function, ...) function
/* UI_DEV_CREATE/DESTROY omit the optional argument. Keep both call forms valid
 * strict C11 while explicitly preserving Bionic's signed request bit pattern. */
#define ioctl(...) RECORD_IOCTL_SELECT(__VA_ARGS__, RECORD_IOCTL_3, RECORD_IOCTL_2, unused)(__VA_ARGS__)
#include "../onn_input_guard.c"
#undef ioctl
#undef RECORD_IOCTL_SELECT
#undef RECORD_IOCTL_3
#undef RECORD_IOCTL_2
#undef main
#include <assert.h>

typedef struct {
    int fd;
    unsigned acquires;
    unsigned releases;
    int held;
} EvdevBoundary;

static EvdevBoundary evdev[MAX_DEVICES];
static unsigned evdev_count;

static int recording_ioctl(int fd, RecordingIoctlRequest request, ...) {
    EvdevBoundary *boundary = NULL;
    for (unsigned i = 0; i < evdev_count; ++i)
        if (evdev[i].fd == fd) boundary = &evdev[i];
    assert(boundary != NULL);
    va_list args;
    va_start(args, request);
    if (request == (RecordingIoctlRequest)EVIOCGKEY(KEY_BYTES)) {
        unsigned char *keys = va_arg(args, unsigned char *);
        memset(keys, 0, KEY_BYTES);
        if (boundary->held) keys[KEY_POWER / 8] = (unsigned char)(1U << (KEY_POWER % 8));
    } else {
        assert(request == (RecordingIoctlRequest)EVIOCGRAB);
        int acquire = va_arg(args, int);
        assert(acquire == 0 || acquire == 1);
        if (acquire) ++boundary->acquires;
        else ++boundary->releases;
    }
    va_end(args);
    return 0;
}

static Runtime fresh_runtime(void) {
    Runtime r;
    memset(&r, 0, sizeof(r));
    r.bridge_fd = -1;
    r.signal_fd = -1;
    r.lock_fd = -1;
    r.topology_fd = -1;
    evdev_count = 0;
    memset(evdev, 0, sizeof(evdev));
    return r;
}

static int add_input(Runtime *r, unsigned slot, InputSource source) {
    int pipefd[2];
    assert(pipe2(pipefd, O_NONBLOCK | O_CLOEXEC) == 0);
    Device *d = &r->devices[slot];
    d->phase = SLOT_OPEN;
    d->fd = pipefd[0];
    d->input_id = slot + 20;
    d->source = source;
    (void)snprintf(d->name, sizeof(d->name), "%s", source_name(source));
    assert(evdev_count < MAX_DEVICES);
    evdev[evdev_count++].fd = pipefd[0];
    return pipefd[1];
}

static void enqueue(int fd, uint16_t code, int value) {
    struct input_event event;
    memset(&event, 0, sizeof(event));
    event.type = EV_KEY;
    event.code = code;
    event.value = value;
    assert(write(fd, &event, sizeof(event)) == (ssize_t)sizeof(event));
}

static void arm(Runtime *r) {
    r->lease = lease_arm((Lease){0}, clock_ms(CLOCK_BOOTTIME),
        clock_ms(CLOCK_REALTIME), 12000, clock_ms(CLOCK_REALTIME) + 30000);
    assert(r->lease.phase == LEASE_ARMED);
    r->bridge_phase = BRIDGE_READY;
}

static void output_contains(Runtime *r, const char *expected) {
    assert(r->output_length < sizeof(r->output));
    r->output[r->output_length] = '\0';
    assert(strstr(r->output, expected) != NULL);
}

static void close_inputs(Runtime *r, int *writers, unsigned count) {
    for (unsigned i = 0; i < count; ++i) {
        assert(close(writers[i]) == 0);
        if (r->devices[i].phase == SLOT_OPEN) assert(close(r->devices[i].fd) == 0);
    }
}

static void test_only_enrolled_sources_acquire_and_release(void) {
    Runtime r = fresh_runtime();
    const InputSource sources[] = {SOURCE_PHYSICAL, SOURCE_CEC, SOURCE_OTHER_POWER,
        SOURCE_ASSISTANT, SOURCE_PHONE, SOURCE_BRIDGE, SOURCE_OTHER};
    int writers[sizeof(sources) / sizeof(sources[0])];
    const unsigned count = (unsigned)(sizeof(sources) / sizeof(sources[0]));
    for (unsigned i = 0; i < count; ++i) writers[i] = add_input(&r, i, sources[i]);

    r.bridge_phase = BRIDGE_READY;
    try_grabs(&r);
    for (unsigned i = 0; i < count; ++i) assert(evdev[i].acquires == 0);
    arm(&r);
    r.bridge_phase = BRIDGE_ABSENT;
    try_grabs(&r);
    for (unsigned i = 0; i < count; ++i) assert(evdev[i].acquires == 0);
    r.bridge_phase = BRIDGE_READY;
    evdev[1].held = 1; /* A CEC down seen by Android still owns its release. */
    try_grabs(&r);
    assert(evdev[1].acquires == 0 && r.devices[1].grab == GRAB_INACTIVE);
    evdev[1].held = 0;
    try_grabs(&r);
    for (unsigned i = 0; i < count; ++i) {
        unsigned expected = i < 4 ? 1U : 0U;
        assert(evdev[i].acquires == expected);
        assert(r.devices[i].grab == (i < 4 ? GRAB_ACTIVE : GRAB_INACTIVE));
    }
    output_contains(&r, "\"kind\":\"grabbed\",\"source\":\"cec\"");
    output_contains(&r, "\"kind\":\"grabbed\",\"source\":\"other_power\"");
    output_contains(&r, "\"kind\":\"grabbed\",\"source\":\"assistant\"");

    apply_command(&r, "DISARM");
    assert(r.lease.phase == LEASE_DISARMED);
    for (unsigned i = 0; i < count; ++i) {
        assert(evdev[i].releases == (i < 4 ? 1U : 0U));
        assert(r.devices[i].grab == GRAB_INACTIVE);
    }
    try_grabs(&r);
    for (unsigned i = 0; i < count; ++i) assert(evdev[i].acquires == (i < 4 ? 1U : 0U));
    close_inputs(&r, writers, count);
}

static void test_actual_reader_filters_power_and_preserves_phone(void) {
    Runtime r = fresh_runtime();
    const InputSource sources[] = {SOURCE_PHYSICAL, SOURCE_CEC, SOURCE_OTHER_POWER,
        SOURCE_ASSISTANT, SOURCE_PHONE};
    int writers[sizeof(sources) / sizeof(sources[0])];
    const unsigned count = (unsigned)(sizeof(sources) / sizeof(sources[0]));
    for (unsigned i = 0; i < count; ++i) writers[i] = add_input(&r, i, sources[i]);
    arm(&r);
    try_grabs(&r);
    for (unsigned i = 0; i < count; ++i) {
        r.output_length = 0;
        enqueue(writers[i], KEY_POWER, 1);
        enqueue(writers[i], KEY_POWER, 0);
        read_device(&r, i);
        output_contains(&r, i < 4 ? "\"value\":1,\"action\":\"blocked\"" :
                                   "\"value\":1,\"action\":\"observed\"");
        output_contains(&r, i < 4 ? "\"value\":0,\"action\":\"blocked\"" :
                                   "\"value\":0,\"action\":\"observed\"");
        assert(r.phase == RUN_CONTINUE);
    }
    apply_command(&r, "DISARM");
    close_inputs(&r, writers, count);
}

static void test_volume_stays_balanced_between_hardware_sources(void) {
    Runtime r = fresh_runtime();
    int writers[] = {add_input(&r, 0, SOURCE_PHYSICAL), add_input(&r, 1, SOURCE_CEC)};
    int volume[2];
    assert(pipe2(volume, O_NONBLOCK | O_CLOEXEC) == 0);
    arm(&r);
    r.bridge_fd = volume[1];
    try_grabs(&r);
    enqueue(writers[0], KEY_VOLUMEUP, 1);
    read_device(&r, 0);
    enqueue(writers[1], KEY_VOLUMEUP, 1);
    read_device(&r, 1);
    enqueue(writers[0], KEY_VOLUMEUP, 0);
    read_device(&r, 0);
    apply_command(&r, "DISARM"); /* Emits the one still-held CEC volume UP. */
    struct input_event events[4];
    assert(read(volume[0], events, sizeof(events)) == (ssize_t)sizeof(events));
    assert(events[0].type == EV_KEY && events[0].code == KEY_VOLUMEUP && events[0].value == 1);
    assert(events[1].type == EV_SYN);
    assert(events[2].type == EV_KEY && events[2].code == KEY_VOLUMEUP && events[2].value == 0);
    assert(events[3].type == EV_SYN);
    struct input_event extra;
    assert(read(volume[0], &extra, sizeof(extra)) < 0 && errno == EAGAIN);
    assert(close(volume[0]) == 0 && close(volume[1]) == 0);
    close_inputs(&r, writers, 2);
}

int main(void) {
    test_only_enrolled_sources_acquire_and_release();
    test_actual_reader_filters_power_and_preserves_phone();
    test_volume_stays_balanced_between_hardware_sources();
    puts("PASS: production grab/release boundaries, power-key reader, phone exemption, balanced cross-source volume");
    return 0;
}
