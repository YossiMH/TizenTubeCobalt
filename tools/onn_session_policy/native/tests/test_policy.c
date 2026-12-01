#include "policy.h"
#include <assert.h>
#include <limits.h>
#include <stdio.h>

static void identities_are_explicit(void) {
    assert(classify_device("Onn-Remote Keyboard", 5, 0x0957, 0x0031) == SOURCE_PHYSICAL);
    assert(classify_device("virtual-remote", 6, 0x18d1, 0x0100) == SOURCE_PHONE);
    assert(classify_device("Onn-Remote Keyboard", 6, 0x0957, 0x0031) == SOURCE_OTHER);
    assert(classify_device("virtual-remote", 5, 0x18d1, 0x0100) == SOURCE_OTHER);
    assert(classify_device("Some Remote", 5, 0x0957, 0x0031) == SOURCE_OTHER);
    assert(classify_device("Onn Policy Volume", 6, 0x1209, 0x1110) == SOURCE_BRIDGE);
    assert(classify_device("cec_input", 0x10, 0x1b8e, 0x0cec) == SOURCE_CEC);
    assert(classify_device("input_ethrcu", 0x10, 1, 1) == SOURCE_OTHER_POWER);
    assert(classify_device("input_btrcu", 0x10, 1, 1) == SOURCE_OTHER_POWER);
    assert(classify_device("vad_keypad", 0x10, 1, 1) == SOURCE_OTHER_POWER);
    assert(classify_device("virtual-search", 6, 0x18d1, 0x0100) == SOURCE_ASSISTANT);
    /* A name alone cannot enroll a different device into a restriction. */
    assert(classify_device("cec_input", 0, 0, 0) == SOURCE_OTHER);
    assert(classify_device("cec_input", 0x10, 0x1b8e, 0x0ced) == SOURCE_OTHER);
    assert(classify_device("input_ethrcu", 0, 1, 1) == SOURCE_OTHER);
    assert(classify_device("input_btrcu", 0x10, 1, 2) == SOURCE_OTHER);
    assert(classify_device("vad_keypad", 0x10, 2, 1) == SOURCE_OTHER);
    assert(classify_device("virtual-search", 5, 0x18d1, 0x0100) == SOURCE_OTHER);
    assert(classify_device("virtual-search", 6, 0x18d1, 0x0101) == SOURCE_OTHER);
    assert(classify_device("virtual-search-2", 6, 0x18d1, 0x0100) == SOURCE_OTHER);
    assert(classify_device("virtual-remote-2", 6, 0x18d1, 0x0100) == SOURCE_OTHER);
}

static void lease_requires_fresh_authenticated_heartbeat(void) {
    Lease lease = {0};
    lease = lease_arm(lease, 1000, 100000, 15000, 160000);
    assert(lease.phase == LEASE_ARMED);
    assert(lease_tick(lease, 15999, 114999).phase == LEASE_ARMED);
    assert(lease_tick(lease, 16000, 115000).phase == LEASE_DISARMED);
    lease = lease_arm(lease, 10000, 109000, 15000, 160000);
    assert(lease.heartbeat_deadline_ms == 25000);
    assert(lease_tick(lease, 25000, 124000).phase == LEASE_DISARMED);
    assert(lease_arm(lease, 11000, 110000, 15001, 160000).phase == LEASE_DISARMED);
    assert(lease_arm(lease, 11000, 110000, 0, 160000).phase == LEASE_DISARMED);
    assert(lease_arm(lease, 11000, 110000, 1000, 109999).phase == LEASE_DISARMED);
    assert(lease_arm(lease, 11000, 110000, 1000, INT64_MAX).phase == LEASE_DISARMED);
}

static void sleep_and_clock_changes_cannot_extend_session(void) {
    Lease lease = lease_arm((Lease){0}, 1000, 100000, 15000, 160000);
    lease = lease_arm(lease, 50000, 90000, 15000, 160000);
    assert(lease.session_boottime_deadline_ms == 61000);
    assert(lease_tick(lease, 61000, 101000).phase == LEASE_DISARMED);
    lease = lease_arm((Lease){0}, 1000, 100000, 15000, 160000);
    assert(lease_tick(lease, 2000, 160001).phase == LEASE_DISARMED);
    assert(lease_arm(lease, 2000, 101000, 15000, 170000).phase == LEASE_DISARMED);
}

static void physical_volume_stays_paired_across_release_and_disconnect(void) {
    VolumeState state = {0};
    VolumeResult r = volume_update(state, 0, 115, 1);
    assert(r.transition == VOLUME_EMIT && r.value == 1 && r.code == 115);
    state = r.next;
    r = volume_update(state, 0, 115, 2);
    assert(r.transition == VOLUME_EMIT && r.value == 2);
    state = r.next;
    r = volume_update(state, 1, 115, 1);
    assert(r.transition == VOLUME_IGNORE);
    state = r.next;
    r = volume_update(state, 0, 115, 0);
    assert(r.transition == VOLUME_IGNORE);
    state = r.next;
    r = volume_update(state, 1, 115, 0);
    assert(r.transition == VOLUME_EMIT && r.value == 0);
    state = r.next;
    assert(volume_update(state, 1, 115, 0).transition == VOLUME_IGNORE);
    state = volume_update(state, 2, 114, 1).next;
    state = volume_update(state, 2, 113, 1).next;
    VolumeRelease released = volume_release_device(state, 2);
    assert(released.count == 2);
    assert(released.events[0].value == 0 && released.events[1].value == 0);
    assert(volume_release_all(released.next).count == 0);
    state = volume_update((VolumeState){0}, 5, 115, 1).next;
    released = volume_release_all(state);
    assert(released.count == 1 && released.events[0].code == 115 && released.events[0].value == 0);
    assert(volume_update(released.next, 5, 115, 2).transition == VOLUME_IGNORE);
}

static void known_hardware_and_assistant_keys_are_blocked(void) {
    const InputSource restricted[] = {SOURCE_PHYSICAL, SOURCE_CEC,
        SOURCE_OTHER_POWER, SOURCE_ASSISTANT};
    const InputSource untouched[] = {SOURCE_PHONE, SOURCE_BRIDGE, SOURCE_OTHER};
    for (unsigned i = 0; i < sizeof(restricted) / sizeof(restricted[0]); ++i) {
        assert(should_grab_source(restricted[i]));
        assert(key_action(restricted[i], GRAB_ACTIVE, 115) == KEY_FORWARD_VOLUME);
        assert(key_action(restricted[i], GRAB_ACTIVE, 114) == KEY_FORWARD_VOLUME);
        assert(key_action(restricted[i], GRAB_ACTIVE, 113) == KEY_FORWARD_VOLUME);
        assert(key_action(restricted[i], GRAB_ACTIVE, 102) == KEY_BLOCK);
        assert(key_action(restricted[i], GRAB_ACTIVE, 116) == KEY_BLOCK);
        assert(key_action(restricted[i], GRAB_ACTIVE, 142) == KEY_BLOCK);
        assert(key_action(restricted[i], GRAB_INACTIVE, 116) == KEY_OBSERVE);
    }
    for (unsigned i = 0; i < sizeof(untouched) / sizeof(untouched[0]); ++i) {
        assert(!should_grab_source(untouched[i]));
        assert(key_action(untouched[i], GRAB_INACTIVE, 116) == KEY_OBSERVE);
        assert(key_action(untouched[i], GRAB_ACTIVE, 116) == KEY_OBSERVE);
        assert(key_action(untouched[i], GRAB_ACTIVE, 115) == KEY_OBSERVE);
    }
    assert(!should_grab_source((InputSource)-1));
    assert(!should_grab_source((InputSource)99));
}

int main(void) {
    identities_are_explicit();
    lease_requires_fresh_authenticated_heartbeat();
    sleep_and_clock_changes_cannot_extend_session();
    physical_volume_stays_paired_across_release_and_disconnect();
    known_hardware_and_assistant_keys_are_blocked();
    puts("PASS: exact input identities, finite leases, hardware/assistant key filtering, paired volume, phone bypass");
    return 0;
}

