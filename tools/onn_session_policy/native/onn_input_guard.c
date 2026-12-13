#define _GNU_SOURCE
#include "policy.h"
#include <dirent.h>
#include <errno.h>
#include <fcntl.h>
#include <inttypes.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <poll.h>
#include <signal.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/file.h>
#include <sys/inotify.h>
#include <sys/signalfd.h>
#include <sys/stat.h>
#include <time.h>
#include <unistd.h>

#define MAX_DEVICES 32
#define OUTPUT_SIZE 65536
#define COMMAND_SIZE 256
#define KEY_BYTES ((KEY_MAX + 8) / 8)

typedef enum { SLOT_EMPTY, SLOT_OPEN } SlotPhase;
typedef enum { BRIDGE_ABSENT, BRIDGE_STARTING, BRIDGE_READY } BridgePhase;

/* The Onn can register the volume device slowly while waking. Keep
 * phone input monitoring active, but do not grab before BRIDGE_READY. */
#define VOLUME_READY_TIMEOUT_MS 5000
typedef enum { BRIDGE_IDENTITY_UNKNOWN, BRIDGE_IDENTITY_SYSFS } BridgeIdentity;
typedef enum { RUN_CONTINUE, RUN_STOP } RunPhase;
typedef enum { MODE_CONTROLLED, MODE_OBSERVE } RunMode;
typedef enum { DRAIN_CLEAR, DRAIN_BUSY, DRAIN_UNAVAILABLE } DrainResult;
typedef enum { TOPOLOGY_UNWATCHED, TOPOLOGY_WATCHING, TOPOLOGY_PENDING, TOPOLOGY_LOST } TopologyPhase;
typedef enum { GAP_NOT_REPORTED, GAP_REPORTED } GapReport;
typedef enum { DISCOVERY_INITIAL, DISCOVERY_COMPLETE } DiscoveryPhase;
typedef struct { unsigned input_id; GapReport gap; } PendingNode;

typedef struct {
    SlotPhase phase;
    int fd;
    unsigned input_id;
    InputSource source;
    GrabPhase grab;
    char name[80];
    char path[80];
    uint64_t inode;
    GapReport topology_gap;
} Device;

typedef struct {
    SlotPhase phase;
    unsigned input_id;
    InputSource source;
} TopologyNode;

typedef struct {
    Device devices[MAX_DEVICES];
    Lease lease;
    VolumeState volume;
    BridgePhase bridge_phase;
    int bridge_fd;
    BridgeIdentity bridge_identity;
    char bridge_sysname[32];
    int signal_fd;
    int lock_fd;
    int topology_fd;
    int topology_watch;
    TopologyPhase topology_phase;
    uint32_t topology_generation;
    DiscoveryPhase discovery_phase;
    PendingNode topology_pending[MAX_DEVICES];
    unsigned topology_pending_count;
    TopologyNode topology_nodes[MAX_DEVICES];
    const char *input_directory;
    int bridge_warm_attempted;
    int bridge_waiting_for_first_arm;
    int64_t bridge_ready_by_ms;
    int64_t bridge_created_ms;
    int64_t next_discovery_ms;
    int64_t end_ms;
    RunMode mode;
    RunPhase phase;
    int result;
    char output[OUTPUT_SIZE];
    size_t output_length;
    char command[COMMAND_SIZE];
    size_t command_length;
} Runtime;

static void check_topology(Runtime *r);
static void read_device(Runtime *r, unsigned slot);
static void close_device(Runtime *r, unsigned slot, const char *reason);

static int64_t clock_ms(clockid_t which) {
    struct timespec now;
    if (clock_gettime(which, &now) != 0) return -1;
    return (int64_t)now.tv_sec * 1000 + now.tv_nsec / 1000000;
}

/* The only control channel is the inherited subprocess pipe. No listener or
 * world-writable control file exists. Output backpressure fails open. */
static void emit(Runtime *r, const char *format, ...) {
    if (r->phase == RUN_STOP && r->result != 0) return;
    char line[1200];
    va_list ap;
    va_start(ap, format);
    int count = vsnprintf(line, sizeof(line), format, ap);
    va_end(ap);
    if (count < 0 || (size_t)count + 1 >= sizeof(line) ||
        (size_t)count + 1 > OUTPUT_SIZE - r->output_length) {
        r->phase = RUN_STOP;
        r->result = 20;
        return;
    }
    memcpy(r->output + r->output_length, line, (size_t)count);
    r->output_length += (size_t)count;
    r->output[r->output_length++] = '\n';
}

static void flush_output(Runtime *r) {
    while (r->output_length != 0) {
        ssize_t count = write(STDOUT_FILENO, r->output, r->output_length);
        if (count > 0) {
            r->output_length -= (size_t)count;
            memmove(r->output, r->output + count, r->output_length);
        } else if (count < 0 && errno == EINTR) {
            continue;
        } else if (count < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            return;
        } else {
            r->phase = RUN_STOP;
            r->result = 21;
            return;
        }
    }
}

static int bridge_write(int fd, unsigned code, int value) {
    struct input_event events[2];
    memset(events, 0, sizeof(events));
    events[0].type = EV_KEY;
    events[0].code = (uint16_t)code;
    events[0].value = value;
    events[1].type = EV_SYN;
    events[1].code = SYN_REPORT;
    ssize_t result;
    do { result = write(fd, events, sizeof(events)); } while (result < 0 && errno == EINTR);
    return result == (ssize_t)sizeof(events) ? 0 : -1;
}

static int bridge_create(void) {
    int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    if (ioctl(fd, UI_SET_EVBIT, EV_KEY) < 0 || ioctl(fd, UI_SET_EVBIT, EV_SYN) < 0 ||
        ioctl(fd, UI_SET_KEYBIT, KEY_MUTE) < 0 ||
        ioctl(fd, UI_SET_KEYBIT, KEY_VOLUMEDOWN) < 0 ||
        ioctl(fd, UI_SET_KEYBIT, KEY_VOLUMEUP) < 0) {
        int saved = errno; close(fd); errno = saved; return -1;
    }
    struct uinput_user_dev device;
    memset(&device, 0, sizeof(device));
    (void)snprintf(device.name, sizeof(device.name), "Onn Policy Volume");
    device.id.bustype = BUS_VIRTUAL;
    device.id.vendor = 0x1209;
    device.id.product = 0x1110;
    device.id.version = 1;
    if (write(fd, &device, sizeof(device)) != (ssize_t)sizeof(device) ||
        ioctl(fd, UI_DEV_CREATE) < 0) {
        int saved = errno; close(fd); errno = saved; return -1;
    }
    return fd;
}

static int valid_bridge_sysname(const char *name) {
    unsigned id;
    char extra, canonical[32];
    if (sscanf(name, "input%u%c", &id, &extra) != 1) return 0;
    int count = snprintf(canonical, sizeof(canonical), "input%u", id);
    return count > 0 && (size_t)count < sizeof(canonical) && strcmp(name, canonical) == 0;
}

static void capture_bridge_identity(Runtime *r) {
    r->bridge_identity = BRIDGE_IDENTITY_UNKNOWN;
    memset(r->bridge_sysname, 0, sizeof(r->bridge_sysname));
    if (r->bridge_fd >= 0 &&
            ioctl(r->bridge_fd, UI_GET_SYSNAME(sizeof(r->bridge_sysname) - 1), r->bridge_sysname) >= 0
            && valid_bridge_sysname(r->bridge_sysname))
        r->bridge_identity = BRIDGE_IDENTITY_SYSFS;
}

static int own_bridge_link_matches(const char *sysname, unsigned input_id, const char *target) {
    char expected[128];
    if (!valid_bridge_sysname(sysname)) return 0;
    int count = snprintf(expected, sizeof(expected), "../../devices/virtual/input/%s/event%u",
                         sysname, input_id);
    return count > 0 && (size_t)count < sizeof(expected) && strcmp(expected, target) == 0;
}

static int own_bridge_node(Runtime *r, unsigned input_id) {
    if (r->bridge_fd < 0 || r->bridge_phase == BRIDGE_ABSENT
            || r->bridge_identity != BRIDGE_IDENTITY_SYSFS) return 0;
    char path[80], target[256];
    int count = snprintf(path, sizeof(path), "/sys/class/input/event%u", input_id);
    if (count <= 0 || (size_t)count >= sizeof(path)) return 0;
    ssize_t size = readlink(path, target, sizeof(target) - 1);
    if (size < 0 || (size_t)size >= sizeof(target) - 1) return 0;
    target[size] = '\0';
    return own_bridge_link_matches(r->bridge_sysname, input_id, target);
}

static void bridge_destroy(Runtime *r) {
    if (r->bridge_fd >= 0) {
        (void)ioctl(r->bridge_fd, UI_DEV_DESTROY);
        (void)close(r->bridge_fd);
    }
    r->bridge_fd = -1;
    r->bridge_phase = BRIDGE_ABSENT;
    r->bridge_identity = BRIDGE_IDENTITY_UNKNOWN;
    r->bridge_sysname[0] = '\0';
}

static void release_volume(Runtime *r, VolumeRelease release) {
    for (unsigned i = 0; i < release.count; ++i) {
        if (r->bridge_fd >= 0 &&
            bridge_write(r->bridge_fd, release.events[i].code, 0) < 0) {
            r->phase = RUN_STOP;
            r->result = 22;
        }
    }
    r->volume = release.next;
}

static void release_grabs(Runtime *r, const char *reason) {
    release_volume(r, volume_release_all(r->volume));
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        Device *d = &r->devices[i];
        if (d->phase == SLOT_OPEN && d->grab == GRAB_ACTIVE) {
            /* Closing always releases the kernel grab even if ungrab fails. */
            int result = ioctl(d->fd, EVIOCGRAB, 0);
            emit(r, "{\"kind\":\"released\",\"input_id\":%u,\"reason\":\"%s\",\"ioctl_result\":%d}",
                 d->input_id, reason, result);
            d->grab = GRAB_INACTIVE;
            if (result < 0) { (void)close(d->fd); d->phase = SLOT_EMPTY; }
        }
    }
}

static void lose_topology(Runtime *r, const char *reason) {
    if (r->topology_phase == TOPOLOGY_LOST) return;
    r->topology_phase = TOPOLOGY_LOST;
    release_grabs(r, reason);
    r->lease = (Lease){0};
    emit(r, "{\"kind\":\"error\",\"operation\":\"input_topology\",\"reason\":\"%s\"}", reason);
    r->phase = RUN_STOP;
    r->result = 37;
}

/* A device lifecycle gap does not grant the physical handset control. Keep
 * the existing finite lease, but report loss of recovery continuity before any
 * later key, STATUS or DRAIN. The controller latches this generation for the
 * current run and must not reverse an unobserved parent action. */
static void suspend_recovery(Runtime *r, unsigned input_id, const char *reason) {
    if (r->phase == RUN_STOP) return;
    if (r->topology_generation == UINT32_MAX) {
        lose_topology(r, "generation_exhausted");
        return;
    }
    ++r->topology_generation;
    emit(r, "{\"kind\":\"recovery_suspended\",\"topology_generation\":%" PRIu32
            ",\"input_id\":%u,\"reason\":\"%s\"}",
            r->topology_generation, input_id, reason);
    r->next_discovery_ms = 0;
}

static void forget_pending_node(Runtime *r, unsigned input_id) {
    unsigned kept = 0;
    for (unsigned i = 0; i < r->topology_pending_count; ++i)
        if (r->topology_pending[i].input_id != input_id)
            r->topology_pending[kept++] = r->topology_pending[i];
    r->topology_pending_count = kept;
}

static void remember_pending_node(Runtime *r, unsigned input_id) {
    for (unsigned i = 0; i < r->topology_pending_count; ++i)
        if (r->topology_pending[i].input_id == input_id) return;
    if (r->topology_pending_count >= MAX_DEVICES) {
        lose_topology(r, "watch_backlog");
        return;
    }
    r->topology_pending[r->topology_pending_count++] = (PendingNode){input_id, GAP_NOT_REPORTED};
    if (r->topology_phase == TOPOLOGY_WATCHING) r->topology_phase = TOPOLOGY_PENDING;
}

/* The watch is installed before the initial snapshot. A connection can create,
 * use, and remove an evdev node between directory scans. Its queued notification
 * invalidates provenance even if no node remains to discover. */
static int watch_topology(Runtime *r, const char *directory) {
    r->input_directory = directory;
    r->topology_fd = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
    if (r->topology_fd < 0) return -1;
    r->topology_watch = inotify_add_watch(r->topology_fd, directory,
            IN_CREATE | IN_DELETE | IN_MOVED_FROM | IN_MOVED_TO | IN_DELETE_SELF | IN_MOVE_SELF);
    if (r->topology_watch < 0) {
        int saved = errno;
        (void)close(r->topology_fd);
        r->topology_fd = -1;
        errno = saved;
        return -1;
    }
    r->topology_phase = TOPOLOGY_WATCHING;
    return 0;
}

static void remember_topology_node(Runtime *r, unsigned input_id, InputSource source) {
    unsigned available = MAX_DEVICES;
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        TopologyNode *node = &r->topology_nodes[i];
        if (node->phase == SLOT_OPEN && node->input_id == input_id) { node->source = source; return; }
        if (node->phase == SLOT_EMPTY && available == MAX_DEVICES) available = i;
    }
    if (available == MAX_DEVICES) { lose_topology(r, "device_capacity"); return; }
    r->topology_nodes[available] = (TopologyNode){SLOT_OPEN, input_id, source};
}

static int inspect_created_node(Runtime *r, unsigned input_id, GapReport gap) {
    /* UI_GET_SYSNAME binds this exact kernel node to our still-owned uinput fd.
     * Sysfs is ready before ueventd finishes /dev/input permissions. Merely
     * expecting a bridge or seeing a similarly named remote is not proof. */
    if (own_bridge_node(r, input_id)) {
        remember_topology_node(r, input_id, SOURCE_BRIDGE);
        r->next_discovery_ms = 0;
        return 1;
    }
    char path[256], name[80];
    if (snprintf(path, sizeof(path), "%s/event%u", r->input_directory, input_id) >= (int)sizeof(path))
        return 0;
    int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return -1;
    struct input_id id;
    memset(name, 0, sizeof(name));
    int result = ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name);
    if (result >= 0) result = ioctl(fd, EVIOCGID, &id);
    (void)close(fd);
    if (result < 0) return 0;
    InputSource source = classify_device(name, id.bustype, id.vendor, id.product);
    if (source == SOURCE_PHONE && gap == GAP_NOT_REPORTED)
        suspend_recovery(r, input_id, "phone_device_added");
    /* Assistant's separately identified virtual-search keyboard never receives
     * a phone override merely because its input device has appeared. */
    remember_topology_node(r, input_id, source);
    r->next_discovery_ms = 0;
    return r->phase == RUN_STOP ? 0 : 1;
}

static void resolve_topology(Runtime *r) {
    unsigned pending = 0;
    for (unsigned i = 0; i < r->topology_pending_count; ++i) {
        PendingNode node = r->topology_pending[i];
        unsigned input_id = node.input_id;
        int classified = inspect_created_node(r, input_id, node.gap);
        if (classified == 1) continue;
        /* Android may apply a node's permissions asynchronously. An elapsed
         * timeout is not identity evidence: retain this pending record until
         * metadata can be read or an observed deletion removes it. The original
         * finite input lease continues while automatic recovery is suspended. */
        if (node.gap == GAP_NOT_REPORTED) {
            suspend_recovery(r, input_id, "input_node_unclassified");
            if (r->phase == RUN_STOP) return;
            node.gap = GAP_REPORTED;
        }
        r->topology_pending[pending++] = node;
    }
    r->topology_pending_count = pending;
    r->topology_phase = pending == 0 ? TOPOLOGY_WATCHING : TOPOLOGY_PENDING;
}

static void check_topology(Runtime *r) {
    if (r->topology_phase == TOPOLOGY_UNWATCHED || r->topology_phase == TOPOLOGY_LOST) return;
    union { struct inotify_event alignment; char bytes[4096]; } buffer;
    for (unsigned batch = 0; batch < 4; ++batch) {
        ssize_t size = read(r->topology_fd, buffer.bytes, sizeof(buffer.bytes));
        if (size < 0 && errno == EINTR) continue;
        if (size < 0 && (errno == EAGAIN || errno == EWOULDBLOCK)) {
            resolve_topology(r);
            return;
        }
        if (size <= 0) { lose_topology(r, "watch_read_failed"); return; }
        size_t offset = 0;
        while (offset < (size_t)size) {
            if ((size_t)size - offset < sizeof(struct inotify_event)) {
                lose_topology(r, "watch_record_invalid"); return;
            }
            const struct inotify_event *event = (const struct inotify_event *)(buffer.bytes + offset);
            size_t length = sizeof(*event) + event->len;
            if (length > (size_t)size - offset) { lose_topology(r, "watch_record_invalid"); return; }
            if ((event->mask & (IN_Q_OVERFLOW | IN_IGNORED | IN_DELETE_SELF | IN_MOVE_SELF)) != 0 ||
                    event->wd != r->topology_watch) {
                lose_topology(r, "watch_history_lost"); return;
            }
            unsigned input_id;
            char extra;
            if (event->len != 0 && memchr(event->name, '\0', event->len) != NULL &&
                    sscanf(event->name, "event%u%c", &input_id, &extra) == 1) {
                if ((event->mask & (IN_DELETE | IN_MOVED_FROM)) != 0) {
                    unsigned known = MAX_DEVICES;
                    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
                        TopologyNode *node = &r->topology_nodes[i];
                        if (node->phase == SLOT_OPEN && node->input_id == input_id) { known = i; break; }
                    }
                    if (known == MAX_DEVICES || r->topology_nodes[known].source == SOURCE_PHONE) {
                        suspend_recovery(r, input_id, known == MAX_DEVICES
                                ? "input_node_transient" : "phone_device_removed");
                        if (r->phase == RUN_STOP) return;
                        for (unsigned i = 0; i < MAX_DEVICES; ++i)
                            if (r->devices[i].phase == SLOT_OPEN && r->devices[i].input_id == input_id
                                    && r->devices[i].source == SOURCE_PHONE) {
                                r->devices[i].topology_gap = GAP_REPORTED;
                                read_device(r, i);  /* Deliver readable positive parent keys before closing. */
                                if (r->phase == RUN_STOP) return;
                                close_device(r, i, "topology_removed");
                            }
                    }
                    if (known != MAX_DEVICES) r->topology_nodes[known].phase = SLOT_EMPTY;
                    forget_pending_node(r, input_id);
                    r->next_discovery_ms = 0;
                }
                if ((event->mask & (IN_CREATE | IN_MOVED_TO)) != 0) {
                    /* A reused event number is a new generation. An old
                     * non-phone identity cannot authorize its later deletion. */
                    for (unsigned i = 0; i < MAX_DEVICES; ++i)
                        if (r->topology_nodes[i].phase == SLOT_OPEN && r->topology_nodes[i].input_id == input_id)
                            r->topology_nodes[i].phase = SLOT_EMPTY;
                    remember_pending_node(r, input_id);
                    if (r->phase == RUN_STOP) return;
                }
            }
            offset += length;
        }
    }
    /* An unbounded hotplug stream cannot starve leases or phone actions. */
    lose_topology(r, "watch_backlog");
}

static void close_device(Runtime *r, unsigned slot, const char *reason) {
    Device *d = &r->devices[slot];
    if (d->phase != SLOT_OPEN) return;
    release_volume(r, volume_release_device(r->volume, slot));
    if (d->source == SOURCE_PHONE && d->topology_gap == GAP_NOT_REPORTED)
        suspend_recovery(r, d->input_id, "phone_device_removed");
    emit(r, "{\"kind\":\"device_removed\",\"source\":\"%s\",\"input_id\":%u,\"reason\":\"%s\"}",
         source_name(d->source), d->input_id, reason);
    (void)close(d->fd);
    memset(d, 0, sizeof(*d));
}

static int device_keys_clear(int fd) {
    unsigned char keys[KEY_BYTES];
    memset(keys, 0, sizeof(keys));
    if (ioctl(fd, EVIOCGKEY(sizeof(keys)), keys) < 0) return -1;
    for (size_t i = 0; i < sizeof(keys); ++i) if (keys[i] != 0) return 0;
    return 1;
}

static void try_grabs(Runtime *r) {
    if (r->lease.phase != LEASE_ARMED || r->bridge_phase != BRIDGE_READY) return;
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        Device *d = &r->devices[i];
        if (d->phase != SLOT_OPEN || !should_grab_source(d->source) ||
            d->grab != GRAB_INACTIVE) continue;
        /* Never steal a device between an Android-observed DOWN and its UP. */
        int clear = device_keys_clear(d->fd);
        if (clear == 0) continue;
        if (clear < 0 || ioctl(d->fd, EVIOCGRAB, 1) < 0) {
            emit(r, "{\"kind\":\"error\",\"operation\":\"grab\",\"input_id\":%u,\"errno\":%d}",
                 d->input_id, errno);
            r->phase = RUN_STOP;
            r->result = 23;
            return;
        }
        /* A press arriving between the snapshot and grab is allowed through.
         * Release immediately and retry after that restricted key is released. */
        if (device_keys_clear(d->fd) != 1) {
            if (ioctl(d->fd, EVIOCGRAB, 0) < 0) close_device(r, i, "arm_race");
            continue;
        }
        d->grab = GRAB_ACTIVE;
        emit(r, "{\"kind\":\"grabbed\",\"source\":\"%s\",\"input_id\":%u,\"boottime_ms\":%" PRId64 "}",
             source_name(d->source), d->input_id, clock_ms(CLOCK_BOOTTIME));
    }
}

static void discover(Runtime *r) {
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        Device *d = &r->devices[i];
        struct stat current;
        if (d->phase == SLOT_OPEN &&
            (stat(d->path, &current) < 0 || current.st_ino != d->inode)) {
            read_device(r, i);  /* Retain any readable final parent keys first. */
            if (r->phase == RUN_STOP) return;
            close_device(r, i, "disconnected");
        }
    }
    const char *input_directory = r->input_directory != NULL ? r->input_directory : "/dev/input";
    DIR *directory = opendir(input_directory);
    if (directory == NULL) {
        emit(r, "{\"kind\":\"error\",\"operation\":\"discover\",\"errno\":%d}", errno);
        r->phase = RUN_STOP;
        r->result = 24;
        return;
    }
    struct dirent *entry;
    for (;;) {
        errno = 0;
        entry = readdir(directory);
        if (entry == NULL) {
            if (errno != 0) lose_topology(r, "directory_read_failed");
            break;
        }
        unsigned event_id;
        char extra;
        if (sscanf(entry->d_name, "event%u%c", &event_id, &extra) != 1) continue;
        unsigned slot = MAX_DEVICES;
        unsigned existing = MAX_DEVICES;
        for (unsigned i = 0; i < MAX_DEVICES; ++i) {
            if (r->devices[i].phase == SLOT_EMPTY && slot == MAX_DEVICES) slot = i;
            if (r->devices[i].phase == SLOT_OPEN && r->devices[i].input_id == event_id) existing = i;
        }
        if (existing != MAX_DEVICES) continue;
        if (slot == MAX_DEVICES) { lose_topology(r, "device_capacity"); break; }
        char path[80], name[80];
        int length = snprintf(path, sizeof(path), "%s/event%u", input_directory, event_id);
        if (length <= 0 || (size_t)length >= sizeof(path)) {
            lose_topology(r, "input_path_invalid"); break;
        }
        int fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
        if (fd < 0) {
            remember_pending_node(r, event_id);
            if (r->phase == RUN_STOP) break;
            continue;
        }
        struct input_id id;
        struct stat file;
        memset(name, 0, sizeof(name));
        if (ioctl(fd, EVIOCGNAME(sizeof(name) - 1), name) < 0 ||
            ioctl(fd, EVIOCGID, &id) < 0 || fstat(fd, &file) < 0) {
            (void)close(fd);
            remember_pending_node(r, event_id);
            if (r->phase == RUN_STOP) break;
            continue;
        }
        InputSource source = classify_device(name, id.bustype, id.vendor, id.product);
        int phone_known = 0;
        for (unsigned i = 0; i < MAX_DEVICES; ++i)
            if (r->topology_nodes[i].phase == SLOT_OPEN && r->topology_nodes[i].input_id == event_id
                    && r->topology_nodes[i].source == SOURCE_PHONE) phone_known = 1;
        if (source == SOURCE_PHONE && r->discovery_phase == DISCOVERY_COMPLETE && !phone_known)
            suspend_recovery(r, event_id, "phone_device_added");
        remember_topology_node(r, event_id, source);
        if (r->phase == RUN_STOP) { (void)close(fd); break; }
        if (source == SOURCE_BRIDGE) {
            if (r->bridge_phase == BRIDGE_STARTING &&
                clock_ms(CLOCK_BOOTTIME) - r->bridge_created_ms >= 500) {
                r->bridge_phase = BRIDGE_READY;
                emit(r, "{\"kind\":\"volume_ready\",\"input_id\":%u}", event_id);
            }
            (void)close(fd); continue;
        }
        if (source == SOURCE_OTHER) { (void)close(fd); continue; }
        Device *d = &r->devices[slot];
        memset(d, 0, sizeof(*d));
        d->phase = SLOT_OPEN;
        d->fd = fd;
        d->input_id = event_id;
        d->source = source;
        d->inode = file.st_ino;
        (void)snprintf(d->name, sizeof(d->name), "%s", name);
        (void)snprintf(d->path, sizeof(d->path), "%s", path);
        emit(r, "{\"kind\":\"device\",\"source\":\"%s\",\"input_id\":%u,\"name\":\"%s\",\"bus\":%u,\"vendor\":%u,\"product\":%u}",
             source_name(source), event_id, name, id.bustype, id.vendor, id.product);
    }
    (void)closedir(directory);
    if (r->phase != RUN_STOP) r->discovery_phase = DISCOVERY_COMPLETE;
}

static void read_device(Runtime *r, unsigned slot) {
    Device *d = &r->devices[slot];
    /* DRAIN can close a phone before the main loop reaches its old poll slot. */
    if (d->phase != SLOT_OPEN) return;
    struct input_event events[32];
    ssize_t bytes;
    unsigned batches = 0;
    while ((bytes = read(d->fd, events, sizeof(events))) > 0) {
        if (bytes % (ssize_t)sizeof(events[0]) != 0) {
            r->phase = RUN_STOP; r->result = 25; return;
        }
        size_t count = (size_t)bytes / sizeof(events[0]);
        for (size_t i = 0; i < count; ++i) {
            struct input_event *e = &events[i];
            if (e->type == EV_SYN && e->code == SYN_DROPPED) {
                /* No guessed recovery after lost events: release and restart. */
                emit(r, "{\"kind\":\"error\",\"operation\":\"input_overflow\",\"input_id\":%u}", d->input_id);
                r->phase = RUN_STOP; r->result = 26; return;
            }
            if (e->type != EV_KEY) continue;
            KeyAction action = key_action(d->source, d->grab, e->code);
            if (action == KEY_FORWARD_VOLUME) {
                VolumeResult volume = volume_update(r->volume, slot, e->code, e->value);
                if (volume.transition == VOLUME_EMIT &&
                    bridge_write(r->bridge_fd, volume.code, volume.value) < 0) {
                    emit(r, "{\"kind\":\"error\",\"operation\":\"volume_write\",\"errno\":%d}", errno);
                    r->phase = RUN_STOP; r->result = 27; return;
                }
                r->volume = volume.next;
            }
            const char *action_name = action == KEY_BLOCK ? "blocked" :
                                      action == KEY_FORWARD_VOLUME ? "volume_forwarded" : "observed";
            emit(r, "{\"kind\":\"key\",\"source\":\"%s\",\"input_id\":%u,\"name\":\"%s\",\"code\":%u,\"value\":%d,\"action\":\"%s\",\"monotonic_ms\":%" PRId64 ",\"boottime_ms\":%" PRId64 ",\"wall_ms\":%" PRId64 "}",
                 source_name(d->source), d->input_id, d->name, e->code, e->value, action_name,
                 clock_ms(CLOCK_MONOTONIC), clock_ms(CLOCK_BOOTTIME), clock_ms(CLOCK_REALTIME));
            if (r->phase == RUN_STOP) return;
        }
        /* Bounded input work keeps lease checks and phone controls responsive. */
        if (++batches >= 4) return;
    }
    if (bytes == 0 || (bytes < 0 && errno == ENODEV)) {
        close_device(r, slot, "read_closed");
    } else if (bytes < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR) {
        emit(r, "{\"kind\":\"error\",\"operation\":\"input_read\",\"input_id\":%u,\"errno\":%d}",
             d->input_id, errno);
        r->phase = RUN_STOP;
        r->result = 39;
    }
}

static uint32_t parse_drain_nonce(const char *command) {
    if (strncmp(command, "DRAIN ", 6) != 0) return 0;
    uint32_t nonce = 0;
    for (const char *at = command + 6; *at != '\0'; ++at) {
        if (*at < '0' || *at > '9') return 0;
        uint32_t digit = (uint32_t)(*at - '0');
        if (nonce > ((uint32_t)INT32_MAX - digit) / 10) return 0;
        nonce = nonce * 10 + digit;
    }
    return nonce;
}

static int recovery_topology_ready(const Runtime *r) {
    if (r->topology_fd < 0 || r->topology_phase != TOPOLOGY_WATCHING ||
        r->topology_pending_count != 0 || r->discovery_phase != DISCOVERY_COMPLETE) return 0;
    /* The watcher can identify a newly connected phone before the discovery
     * loop opens its reader. Do not mistake that gap for a proven empty set. */
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        const TopologyNode *node = &r->topology_nodes[i];
        if (node->phase != SLOT_OPEN || node->source != SOURCE_PHONE) continue;
        int opened = 0;
        for (unsigned j = 0; j < MAX_DEVICES; ++j)
            if (r->devices[j].phase == SLOT_OPEN && r->devices[j].source == SOURCE_PHONE &&
                r->devices[j].input_id == node->input_id) opened = 1;
        if (!opened) return 0;
    }
    return 1;
}

static void drain_phone_inputs(Runtime *r, uint32_t nonce, uint32_t generation) {
    check_topology(r);
    if (r->phase == RUN_STOP) return;
    struct pollfd fds[MAX_DEVICES + 1];
    unsigned slots[MAX_DEVICES];
    nfds_t count = 0;
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        Device *d = &r->devices[i];
        if (d->phase != SLOT_OPEN || d->source != SOURCE_PHONE) continue;
        slots[count] = i;
        fds[count++] = (struct pollfd){d->fd, POLLIN, 0};
    }
    DrainResult result = !recovery_topology_ready(r)
            || generation != r->topology_generation ? DRAIN_UNAVAILABLE : DRAIN_CLEAR;
    for (nfds_t i = 0; i < count; ++i) {
        read_device(r, slots[i]);
        /* A terminal input/output failure cannot acknowledge a safe barrier. */
        if (r->phase == RUN_STOP) return;
        Device *d = &r->devices[slots[i]];
        if (d->phase != SLOT_OPEN || d->source != SOURCE_PHONE || d->fd != fds[i].fd) {
            fds[i].fd = -1;
            result = DRAIN_UNAVAILABLE;
        }
    }
    /* read_device is bounded to 4 x 32 records per device. An unread backlog,
     * disappearance, poll failure, or unresolved source never acknowledges clear.
     * A complete, continuously watched empty phone set is valid protocol-4 proof;
     * it does not invent a phone key or override. Check the watcher on both sides.
     * This is an ordered point-in-time barrier, not a promise about later keys. */
    check_topology(r);
    if (r->phase == RUN_STOP) return;
    fds[count] = (struct pollfd){r->topology_fd, POLLIN, 0};
    if (poll(fds, count + 1, 0) < 0) {
        result = DRAIN_UNAVAILABLE;
    } else {
        for (nfds_t i = 0; i < count; ++i) {
            if ((fds[i].revents & (POLLHUP | POLLERR | POLLNVAL)) != 0)
                result = DRAIN_UNAVAILABLE;
            else if ((fds[i].revents & POLLIN) != 0 && result == DRAIN_CLEAR)
                result = DRAIN_BUSY;
        }
        if (fds[count].revents != 0 || !recovery_topology_ready(r)
                || generation != r->topology_generation)
            result = DRAIN_UNAVAILABLE;
    }
    const char *name = result == DRAIN_CLEAR ? "clear" :
                       result == DRAIN_BUSY ? "busy" : "unavailable";
    emit(r, "{\"kind\":\"drain\",\"nonce\":%" PRIu32 ",\"result\":\"%s\",\"topology_generation\":%" PRIu32 "}",
         nonce, name, r->topology_generation);
}

static int start_volume_bridge(Runtime *r, int (*create_device)(void)) {
    int fd = create_device();
    if (fd < 0) return -1;
    r->bridge_fd = fd;
    r->bridge_phase = BRIDGE_STARTING;
    capture_bridge_identity(r);
    r->bridge_created_ms = clock_ms(CLOCK_BOOTTIME);
    r->bridge_ready_by_ms = r->bridge_created_ms + VOLUME_READY_TIMEOUT_MS;
    r->bridge_waiting_for_first_arm = 0;
    r->next_discovery_ms = 0;
    return 0;
}

/* Android can publish a kernel input device several seconds before evdev is
 * available to this process on a cold wake. Register the same volume-only
 * output once during controlled observation, before it is needed. This is not
 * an ARM command: no lease, key events or grabs, and no change to input proof.
 * A failed warm-up leaves the ordinary, fail-closed ARM path available. */
static void warm_volume_bridge(Runtime *r, int (*create_device)(void)) {
    if (r->mode != MODE_CONTROLLED || r->phase != RUN_CONTINUE ||
        r->bridge_warm_attempted || r->lease.phase != LEASE_DISARMED ||
        r->bridge_phase != BRIDGE_ABSENT || r->bridge_fd >= 0 ||
        !recovery_topology_ready(r)) return;
    r->bridge_warm_attempted = 1;
    if (start_volume_bridge(r, create_device) == 0) r->bridge_waiting_for_first_arm = 1;
}

static void check_volume_deadline(Runtime *r, int64_t now) {
    if (r->bridge_phase != BRIDGE_STARTING ||
        now <= r->bridge_ready_by_ms) return;
    if (r->lease.phase == LEASE_DISARMED) {
        bridge_destroy(r);
        return;
    }
    emit(r, "{\"kind\":\"error\",\"operation\":\"volume_ready_timeout\"}");
    r->phase = RUN_STOP; r->result = 34;
}

static void apply_command(Runtime *r, const char *command) {
    int64_t ttl, end;
    char extra;
    uint32_t nonce = parse_drain_nonce(command);
    uint32_t generation = r->topology_generation;
    check_topology(r);
    if (r->phase == RUN_STOP) return;
    if (strcmp(command, "DISARM") == 0) {
        release_grabs(r, "controller_disarm");
        r->lease = (Lease){0};
        emit(r, "{\"kind\":\"disarmed\",\"reason\":\"controller_disarm\"}");
    } else if (strcmp(command, "QUIT") == 0) {
        r->phase = RUN_STOP;
    } else if (strcmp(command, "STATUS") == 0) {
        char phones[MAX_DEVICES * 12 + 1];
        size_t used = 0;
        phones[0] = '\0';
        for (unsigned i = 0; i < MAX_DEVICES; ++i) {
            const Device *d = &r->devices[i];
            if (d->phase != SLOT_OPEN || d->source != SOURCE_PHONE) continue;
            int written = snprintf(phones + used, sizeof(phones) - used, "%s%u",
                                   used == 0 ? "" : ",", d->input_id);
            if (written < 0 || (size_t)written >= sizeof(phones) - used) {
                lose_topology(r, "device_capacity");
                return;
            }
            used += (size_t)written;
        }
        emit(r, "{\"kind\":\"status\",\"lease\":\"%s\",\"volume\":\"%s\",\"boottime_ms\":%" PRId64
                ",\"input_watch\":\"healthy\",\"topology\":\"%s\",\"topology_generation\":%" PRIu32
                ",\"phone_inputs\":[%s]}",
             r->lease.phase == LEASE_ARMED ? "armed" : "disarmed",
             r->bridge_phase == BRIDGE_READY ? "ready" : "absent", clock_ms(CLOCK_BOOTTIME),
             recovery_topology_ready(r) ? "settled" : "pending",
             r->topology_generation, phones);
    } else if (nonce != 0) {
        drain_phone_inputs(r, nonce, generation);
    } else if (sscanf(command, "ARM %" SCNd64 " %" SCNd64 " %c", &ttl, &end, &extra) == 2) {
        r->lease = lease_arm(r->lease, clock_ms(CLOCK_BOOTTIME), clock_ms(CLOCK_REALTIME), ttl, end);
        if (r->lease.phase != LEASE_ARMED) {
            release_grabs(r, "invalid_lease");
            emit(r, "{\"kind\":\"disarmed\",\"reason\":\"invalid_lease\"}");
            return;
        }
        if (r->bridge_phase == BRIDGE_ABSENT && start_volume_bridge(r, bridge_create) < 0) {
            emit(r, "{\"kind\":\"error\",\"operation\":\"volume_create\",\"errno\":%d}", errno);
            r->phase = RUN_STOP; r->result = 28; return;
        }
        /* A registration begun while idle must not consume a subsequent
         * active readiness budget. Only the first valid ARM can start that
         * budget; heartbeats never move it or the settling timestamp. */
        if (r->bridge_phase == BRIDGE_STARTING && r->bridge_waiting_for_first_arm) {
            r->bridge_waiting_for_first_arm = 0;
            r->bridge_ready_by_ms = clock_ms(CLOCK_BOOTTIME) + VOLUME_READY_TIMEOUT_MS;
        }
        emit(r, "{\"kind\":\"lease\",\"phase\":\"armed\",\"heartbeat_deadline_ms\":%" PRId64 ",\"session_end_ms\":%" PRId64 "}",
             r->lease.heartbeat_deadline_ms, r->lease.session_epoch_ms);
    } else {
        release_grabs(r, "invalid_command");
        r->lease = (Lease){0};
        emit(r, "{\"kind\":\"disarmed\",\"reason\":\"invalid_command\"}");
    }
}

static void read_commands(Runtime *r) {
    char buffer[512];
    ssize_t count;
    while ((count = read(STDIN_FILENO, buffer, sizeof(buffer))) > 0) {
        for (ssize_t i = 0; i < count; ++i) {
            if (buffer[i] == '\n') {
                r->command[r->command_length] = '\0';
                apply_command(r, r->command);
                r->command_length = 0;
                if (r->phase == RUN_STOP) return;
            } else if (buffer[i] == '\r') {
                continue;
            } else if (buffer[i] == '\0' || r->command_length + 1 >= COMMAND_SIZE) {
                r->phase = RUN_STOP; r->result = 29; return;
            } else {
                r->command[r->command_length++] = buffer[i];
            }
        }
    }
    if (count == 0 || (count < 0 && errno != EAGAIN && errno != EWOULDBLOCK && errno != EINTR)) {
        emit(r, "{\"kind\":\"controller_closed\"}");
        r->phase = RUN_STOP;
    }
}

static int singleton_lock(void) {
    int fd = open("/data/local/tmp/onn-policy-20261110/input_guard.lock",
                  O_CREAT | O_RDWR | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0) return -1;
    if (flock(fd, LOCK_EX | LOCK_NB) < 0) {
        int saved = errno; (void)close(fd); errno = saved; return -1;
    }
    return fd;
}

static int probe(void) {
    Runtime r;
    memset(&r, 0, sizeof(r));
    r.bridge_fd = -1;
    r.lock_fd = singleton_lock();
    if (r.lock_fd < 0) { fprintf(stderr, "probe lock unavailable: %s\n", strerror(errno)); return 9; }
    discover(&r);
    unsigned found = 0;
    int result = 0;
    for (unsigned i = 0; i < MAX_DEVICES; ++i) {
        Device *d = &r.devices[i];
        if (d->phase != SLOT_OPEN || !should_grab_source(d->source)) continue;
        ++found;
        int clear = device_keys_clear(d->fd);
        if (clear != 1) {
            emit(&r, "{\"kind\":\"probe_grab\",\"result\":\"busy_or_unreadable\",\"input_id\":%u}", d->input_id);
            result = 3;
            continue;
        }
        int grabbed = ioctl(d->fd, EVIOCGRAB, 1);
        int saved = errno;
        if (grabbed == 0) {
            int released = ioctl(d->fd, EVIOCGRAB, 0);
            if (released < 0) result = 4;
            emit(&r, "{\"kind\":\"probe_grab\",\"result\":\"%s\",\"input_id\":%u}",
                 released == 0 ? "passed_and_released" : "close_released", d->input_id);
        } else {
            emit(&r, "{\"kind\":\"probe_grab\",\"result\":\"denied\",\"input_id\":%u,\"errno\":%d}", d->input_id, saved);
            result = 5;
        }
        (void)close(d->fd);
        d->phase = SLOT_EMPTY;
    }
    if (found == 0) { emit(&r, "{\"kind\":\"probe_grab\",\"result\":\"physical_missing\"}"); result = 6; }
    r.bridge_fd = bridge_create();
    if (r.bridge_fd < 0) {
        emit(&r, "{\"kind\":\"probe_volume\",\"result\":\"denied\",\"errno\":%d}", errno);
        result = 7;
    } else {
        r.bridge_phase = BRIDGE_STARTING;
        capture_bridge_identity(&r);
        r.bridge_created_ms = clock_ms(CLOCK_BOOTTIME);
        int64_t until = clock_ms(CLOCK_BOOTTIME) + 1500;
        while (r.bridge_phase != BRIDGE_READY && clock_ms(CLOCK_BOOTTIME) < until) {
            (void)poll(NULL, 0, 20);
            discover(&r);
        }
        emit(&r, "{\"kind\":\"probe_volume\",\"result\":\"%s\",\"keys_sent\":0}",
             r.bridge_phase == BRIDGE_READY ? "created_ready_destroyed" : "created_not_ready");
        if (r.bridge_phase != BRIDGE_READY) result = 8;
        bridge_destroy(&r);
    }
    for (unsigned i = 0; i < MAX_DEVICES; ++i)
        if (r.devices[i].phase == SLOT_OPEN) (void)close(r.devices[i].fd);
    flush_output(&r);
    (void)close(r.lock_fd);
    return result;
}

static int run(RunMode mode, int64_t duration_ms) {
    Runtime r;
    memset(&r, 0, sizeof(r));
    r.bridge_fd = -1;
    r.signal_fd = -1;
    r.lock_fd = -1;
    r.topology_fd = -1;
    r.mode = mode;
    if (mode == MODE_CONTROLLED) {
        r.lock_fd = singleton_lock();
        if (r.lock_fd < 0) { fprintf(stderr, "guard already running or lock unavailable: %s\n", strerror(errno)); return 36; }
    }
    if (watch_topology(&r, "/dev/input") < 0) {
        fprintf(stderr, "input topology watch unavailable: %s\n", strerror(errno));
        if (r.lock_fd >= 0) (void)close(r.lock_fd);
        return 38;
    }
    r.end_ms = duration_ms > 0 ? clock_ms(CLOCK_BOOTTIME) + duration_ms : INT64_MAX;
    sigset_t signals;
    sigemptyset(&signals);
    sigaddset(&signals, SIGTERM);
    sigaddset(&signals, SIGINT);
    sigaddset(&signals, SIGHUP);
    sigaddset(&signals, SIGPIPE);
    if (sigprocmask(SIG_BLOCK, &signals, NULL) < 0) return 30;
    r.signal_fd = signalfd(-1, &signals, SFD_CLOEXEC | SFD_NONBLOCK);
    if (r.signal_fd < 0) return 31;
    int output_flags = fcntl(STDOUT_FILENO, F_GETFL);
    if (output_flags < 0 || fcntl(STDOUT_FILENO, F_SETFL, output_flags | O_NONBLOCK) < 0) return 32;
    if (mode == MODE_CONTROLLED) {
        int input_flags = fcntl(STDIN_FILENO, F_GETFL);
        if (input_flags < 0 || fcntl(STDIN_FILENO, F_SETFL, input_flags | O_NONBLOCK) < 0) return 33;
    }
    emit(&r, "{\"kind\":\"ready\",\"version\":4,\"mode\":\"%s\",\"pid\":%ld,\"max_lease_ms\":15000}",
         mode == MODE_CONTROLLED ? "controlled" : "observe", (long)getpid());
    while (r.phase == RUN_CONTINUE) {
        int64_t now = clock_ms(CLOCK_BOOTTIME);
        if (now >= r.end_ms) break;
        Lease next = lease_tick(r.lease, now, clock_ms(CLOCK_REALTIME));
        if (r.lease.phase == LEASE_ARMED && next.phase != LEASE_ARMED) {
            release_grabs(&r, "lease_expired");
            emit(&r, "{\"kind\":\"disarmed\",\"reason\":\"lease_expired\"}");
        }
        r.lease = next;
        check_topology(&r);
        if (r.phase == RUN_STOP) break;
        if (now >= r.next_discovery_ms) {
            discover(&r);
            r.next_discovery_ms = now + (r.bridge_phase == BRIDGE_STARTING ? 50 : 1000);
        }
        if (r.phase == RUN_STOP) break;
        warm_volume_bridge(&r, bridge_create);
        check_volume_deadline(&r, now);
        try_grabs(&r);
        flush_output(&r);
        if (r.phase == RUN_STOP) break;
        struct pollfd fds[MAX_DEVICES + 4];
        unsigned slots[MAX_DEVICES];
        nfds_t count = 4;
        fds[0] = (struct pollfd){mode == MODE_CONTROLLED ? STDIN_FILENO : -1, POLLIN, 0};
        fds[1] = (struct pollfd){r.signal_fd, POLLIN, 0};
        fds[2] = (struct pollfd){r.output_length != 0 ? STDOUT_FILENO : -1, POLLOUT, 0};
        fds[3] = (struct pollfd){r.topology_fd, POLLIN, 0};
        for (unsigned i = 0; i < MAX_DEVICES; ++i) if (r.devices[i].phase == SLOT_OPEN) {
            slots[count - 4] = i;
            fds[count++] = (struct pollfd){r.devices[i].fd, POLLIN, 0};
        }
        int64_t poll_deadline = r.next_discovery_ms < r.end_ms ? r.next_discovery_ms : r.end_ms;
        if (r.lease.phase == LEASE_ARMED) {
            if (r.lease.heartbeat_deadline_ms < poll_deadline)
                poll_deadline = r.lease.heartbeat_deadline_ms;
            if (r.lease.session_boottime_deadline_ms < poll_deadline)
                poll_deadline = r.lease.session_boottime_deadline_ms;
        }
        int64_t remaining = poll_deadline - clock_ms(CLOCK_BOOTTIME);
        int timeout_ms = remaining <= 0 ? 0 : remaining > 1000 ? 1000 : (int)remaining;
        int waited = poll(fds, count, timeout_ms);
        if (waited < 0 && errno != EINTR) { r.phase = RUN_STOP; r.result = 35; break; }
        /* Hotplug history precedes every controller proof or recovery barrier. */
        if (fds[3].revents != 0) check_topology(&r);
        if (r.phase == RUN_STOP) break;
        if ((fds[0].revents & (POLLIN | POLLHUP | POLLERR | POLLNVAL)) != 0) read_commands(&r);
        if ((fds[1].revents & POLLIN) != 0) r.phase = RUN_STOP;
        if (r.phase == RUN_STOP) break;
        for (nfds_t i = 4; i < count; ++i) {
            if ((fds[i].revents & POLLNVAL) != 0) {
                emit(&r, "{\"kind\":\"error\",\"operation\":\"input_poll\",\"input_id\":%u}",
                     r.devices[slots[i - 4]].input_id);
                r.phase = RUN_STOP; r.result = 39;
                break;
            }
            if ((fds[i].revents & (POLLIN | POLLHUP | POLLERR)) != 0)
                read_device(&r, slots[i - 4]);
            if (r.phase != RUN_STOP && (fds[i].revents & (POLLHUP | POLLERR)) != 0)
                close_device(&r, slots[i - 4], "poll_closed");
            if (r.phase == RUN_STOP) break;
        }
    }
    release_grabs(&r, "process_exit");
    if (r.topology_fd >= 0) (void)close(r.topology_fd);
    bridge_destroy(&r);
    for (unsigned i = 0; i < MAX_DEVICES; ++i)
        if (r.devices[i].phase == SLOT_OPEN) (void)close(r.devices[i].fd);
    (void)close(r.signal_fd);
    if (r.lock_fd >= 0) (void)close(r.lock_fd);
    emit(&r, "{\"kind\":\"stopped\",\"result\":%d}", r.result);
    int64_t until = clock_ms(CLOCK_BOOTTIME) + 200;
    do { flush_output(&r); if (r.output_length != 0) (void)poll(NULL, 0, 10); }
    while (r.output_length != 0 && clock_ms(CLOCK_BOOTTIME) < until);
    return r.result;
}

int main(int argc, char **argv) {
    if (argc == 2 && strcmp(argv[1], "--probe") == 0) return probe();
    if (argc == 2 && strcmp(argv[1], "--run") == 0) return run(MODE_CONTROLLED, 0);
    if (argc == 3 && strcmp(argv[1], "--monitor-ms") == 0) {
        char *end;
        long duration = strtol(argv[2], &end, 10);
        if (*end == '\0' && duration >= 1 && duration <= 30000) return run(MODE_OBSERVE, duration);
    }
    fputs("Usage: onn_input_guard --probe | --run | --monitor-ms 1..30000\n", stderr);
    return 2;
}

