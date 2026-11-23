#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <linux/uinput.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <string.h>
#include <sys/ioctl.h>
#include <time.h>
#include <unistd.h>

/* Bounded real-device acceptance fixture. It creates and removes one phone
 * input identity and never writes a key or other input_event. */
static volatile sig_atomic_t stopping;
static void stop_requested(int signal_number) { (void)signal_number; stopping = 1; }
static long long milliseconds(void) {
    struct timespec value;
    if (clock_gettime(CLOCK_MONOTONIC, &value) != 0) return -1;
    return (long long)value.tv_sec * 1000 + value.tv_nsec / 1000000;
}

int main(void) {
    if (signal(SIGTERM, stop_requested) == SIG_ERR || signal(SIGINT, stop_requested) == SIG_ERR)
        return 2;
    int fd = open("/dev/uinput", O_WRONLY | O_NONBLOCK | O_CLOEXEC);
    if (fd < 0) return 3;
    if (ioctl(fd, UI_SET_EVBIT, EV_KEY) < 0 || ioctl(fd, UI_SET_EVBIT, EV_SYN) < 0 ||
        ioctl(fd, UI_SET_KEYBIT, KEY_POWER) < 0 || ioctl(fd, UI_SET_KEYBIT, KEY_HOMEPAGE) < 0) {
        close(fd); return 4;
    }
    struct uinput_user_dev device;
    memset(&device, 0, sizeof(device));
    (void)snprintf(device.name, sizeof(device.name), "virtual-remote");
    device.id.bustype = BUS_VIRTUAL;
    device.id.vendor = 0x18d1;
    device.id.product = 0x0100;
    device.id.version = 1;
    if (write(fd, &device, sizeof(device)) != (ssize_t)sizeof(device) ||
        ioctl(fd, UI_DEV_CREATE) < 0) {
        close(fd); return 5;
    }
    puts("created_no_keys");
    fflush(stdout);
    long long started = milliseconds();
    int result = 0;
    if (started < 0) result = 6;
    while (!result && !stopping) {
        long long now = milliseconds();
        if (now < 0) { result = 6; break; }
        if (now - started >= 3000) break;
        struct pollfd input = {STDIN_FILENO, POLLIN, 0};
        int ready = poll(&input, 1, 50);
        if (ready > 0) break;
        if (ready < 0 && errno != EINTR) { result = 7; break; }
    }
    if (ioctl(fd, UI_DEV_DESTROY) < 0) result = 8;
    close(fd);
    puts("destroyed_no_keys");
    return result;
}
