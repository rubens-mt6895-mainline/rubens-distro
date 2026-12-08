// rubens-powerkey: the power key means "lock the screen" on this phone.
//
// GNOME has no such action for the power key: gnome-settings-daemon's
// media-keys plugin swallows XF86PowerOff (it holds logind's
// handle-power-key inhibitor) and only offers nothing / suspend / hibernate /
// "interactive" — and interactive is not a menu, it calls
// gnome-session Shutdown, i.e. a shutdown confirmation dialog that powers
// the device off after its 60 s countdown. See docs/POWER.md.
//
// So this helper watches the pmic pwrkey *without* EVIOCGRAB and, per press:
//   - unlocked + panel awake  -> org.gnome.ScreenSaver.Lock (lock + native blank);
//   - locked + panel awake    -> PowerSaveMode=3 (instant blank, no SetActive(false)
//                                so the desktop never flashes and the shield stays up);
//   - panel blanked           -> PowerSaveMode=0 (guaranteed wake even when blanked
//                                directly via PowerSaveMode=3, while native gsd wake
//                                also runs in parallel).
// Everything else stays native:
//   - locking is the same path logind's Lock() takes, so LockedHint, the
//     shield and the idle timer behave as usual;
//   - no brightness/DPMS writes, no private idle timer, no grab.
// Long press is still the PMIC's own hard poweroff.
//
// Runs as a systemd --user unit (needs the input group to read the PMIC evdev node).
// Build: gcc -O2 -Wall -Wextra -o rubens-powerkey rubens-powerkey.c
#include <glob.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/input.h>
#include <poll.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>

#define POWER_KEY "/dev/input/rubens-power"

static void gdbus_call(int system_bus, const char *dest, const char *path,
		       const char *method, const char *const args[],
		       int capture, char *out, size_t outsz)
{
	int fds[2] = { -1, -1 };
	pid_t pid;

	if (capture && out && outsz) {
		out[0] = 0;
		if (pipe(fds) < 0)
			return;
	}
	pid = fork();
	if (pid < 0) {
		fprintf(stderr, "rubens-powerkey: fork: %s\n", strerror(errno));
		if (capture) {
			close(fds[0]);
			close(fds[1]);
		}
		return;
	}
	if (pid == 0) {
		const char *argv[16];
		int i = 0, j;

		/* the user manager does not always export the session bus */
		if (!system_bus && !getenv("DBUS_SESSION_BUS_ADDRESS")) {
			char addr[64];

			snprintf(addr, sizeof(addr), "unix:path=/run/user/%u/bus",
				 (unsigned)getuid());
			setenv("DBUS_SESSION_BUS_ADDRESS", addr, 1);
		}
		if (capture) {
			dup2(fds[1], STDOUT_FILENO);
			close(fds[0]);
			close(fds[1]);
		}
		argv[i++] = "gdbus";
		argv[i++] = "call";
		argv[i++] = system_bus ? "--system" : "--session";
		argv[i++] = "--timeout";
		argv[i++] = "3";
		argv[i++] = "--dest";
		argv[i++] = dest;
		argv[i++] = "--object-path";
		argv[i++] = path;
		argv[i++] = "--method";
		argv[i++] = method;
		if (args) {
			for (j = 0; args[j] && i < 15; j++)
				argv[i++] = args[j];
		}
		argv[i] = NULL;
		execvp("gdbus", (char *const *)argv);
		_exit(127);
	}
	if (!capture)
		return;
	close(fds[1]);
	/* gdbus exits right after the reply, so reading to EOF is bounded and
	   fast; no waitpid needed (SIGCHLD is ignored). */
	if (out && outsz) {
		size_t got = 0;

		while (got + 1 < outsz) {
			ssize_t n = read(fds[0], out + got, outsz - 1 - got);

			if (n <= 0)
				break;
			got += (size_t)n;
		}
		out[got] = 0;
	}
	close(fds[0]);
}

static void set_power_save_mode(int mode)
{
	char val[16];
	const char *args[4];

	snprintf(val, sizeof(val), "<int32 %d>", mode);
	args[0] = "org.gnome.Mutter.DisplayConfig";
	args[1] = "PowerSaveMode";
	args[2] = val;
	args[3] = NULL;
	gdbus_call(0, "org.gnome.Mutter.DisplayConfig",
		   "/org/gnome/Mutter/DisplayConfig",
		   "org.freedesktop.DBus.Properties.Set",
		   args, 0, NULL, 0);
}

/* Check both ScreenSaver.GetActive and logind's LockedHint: gnome-shell can
   leave GetActive returning false while the session is already locked, and
   calling Lock() in that state blocks until the D-Bus timeout. */
static int session_locked(void)
{
	char buf[128];
	const char *args[3];
	const char *p, *end;
	char session_path[96];
	size_t len;

	gdbus_call(0, "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
		   "org.gnome.ScreenSaver.GetActive", NULL, 1,
		   buf, sizeof(buf));
	if (strstr(buf, "(true,"))
		return 1;

	args[0] = "org.freedesktop.login1.User";
	args[1] = "Display";
	args[2] = NULL;
	gdbus_call(1, "org.freedesktop.login1", "/org/freedesktop/login1/user/self",
		   "org.freedesktop.DBus.Properties.Get", args, 1,
		   buf, sizeof(buf));
	p = strstr(buf, "'/org/freedesktop/login1/session/");
	if (!p)
		return 0;
	p++;
	end = strchr(p, '\'');
	if (!end)
		return 0;
	len = (size_t)(end - p);
	if (len >= sizeof(session_path))
		return 0;
	memcpy(session_path, p, len);
	session_path[len] = 0;

	args[0] = "org.freedesktop.login1.Session";
	args[1] = "LockedHint";
	args[2] = NULL;
	gdbus_call(1, "org.freedesktop.login1", session_path,
		   "org.freedesktop.DBus.Properties.Get", args, 1,
		   buf, sizeof(buf));
	return strstr(buf, "true") != NULL;
}

/* DRM card numbers depend on probe order. Read the internal DSI panel. */
static int display_blank(void)
{
    glob_t paths = {0};
    int blank = 0;
    if (glob("/sys/class/drm/card*-DSI-*/dpms", 0, NULL, &paths) == 0) {
        for (size_t i = 0; i < paths.gl_pathc; i++) {
            char state[16];
            FILE *file = fopen(paths.gl_pathv[i], "r");
            if (!file)
                continue;
            int ok = fgets(state, sizeof(state), file) != NULL;
            fclose(file);
            if (ok) {
                blank = strncmp(state, "Off", 3) == 0;
                break;
            }
        }
    }
    globfree(&paths);
    return blank;
}

/* Lock() returns once the shield is up, but when the session is *already*
   locked gnome-shell leaves the call hanging until the 25 s D-Bus timeout.
   So never call it blindly: gate on the saver state, which answers in ~40 ms. */
static void on_power_press(void)
{
	static double last_action_ms;
	struct timespec now;
	double now_ms;
	int blank;

	clock_gettime(CLOCK_MONOTONIC, &now);
	now_ms = now.tv_sec * 1000.0 + now.tv_nsec / 1e6;
	if (last_action_ms && now_ms - last_action_ms < 400)
		return;
	last_action_ms = now_ms;

	/* Sample the panel state FIRST, before any D-Bus roundtrip: a press
	   on a blanked lock screen also wakes it natively (key -> gsd -> KMS
	   commit), and that commit lands within tens of ms. Reading dpms
	   after GetActive (~40 ms) races the wake and misclassifies the
	   press, re-blanking it right away. */
	blank = display_blank();

	if (blank) {
		fprintf(stderr, "rubens-powerkey: wake\n");
		set_power_save_mode(0);
		return;
	}

	if (!session_locked()) {
		/* unlocked: the press means lock */
		fprintf(stderr, "rubens-powerkey: lock\n");
		gdbus_call(0, "org.gnome.ScreenSaver", "/org/gnome/ScreenSaver",
			   "org.gnome.ScreenSaver.Lock", NULL, 0, NULL, 0);
		return;
	}

	/* locked and awake: blank directly via mutter PowerSaveMode=3 without
	   calling SetActive(false), so the lock shield stays up and never
	   flashes the desktop. */
	fprintf(stderr, "rubens-powerkey: blank\n");
	set_power_save_mode(3);
}

int main(int argc, char **argv)
{
	const char *path = argc > 1 ? argv[1] : POWER_KEY;
	int fd;

	/* gdbus children are fire-and-forget */
	signal(SIGCHLD, SIG_IGN);

	for (;;) {
		struct pollfd pfd;

		fd = open(path, O_RDONLY | O_NONBLOCK | O_CLOEXEC);
		if (fd < 0) {
			sleep(1);
			continue;
		}
		fprintf(stderr, "rubens-powerkey: watching %s\n", path);

		for (;;) {
			struct input_event ev[32];
			ssize_t n;
			size_t i, cnt;
			int r;

			pfd.fd = fd;
			pfd.events = POLLIN;
			pfd.revents = 0;
			r = poll(&pfd, 1, -1);
			if (r < 0) {
				if (errno == EINTR)
					continue;
				break;
			}
			if (pfd.revents & (POLLERR | POLLHUP | POLLNVAL))
				break;
			n = read(fd, ev, sizeof(ev));
			if (n <= 0) {
				if (n < 0 && (errno == EAGAIN || errno == EINTR))
					continue;
				break;
			}
			cnt = (size_t)n / sizeof(ev[0]);
			for (i = 0; i < cnt; i++) {
				if (ev[i].type != EV_KEY ||
				    ev[i].code != KEY_POWER ||
				    ev[i].value != 1)
					continue;
				on_power_press();
			}
		}
		close(fd);
		sleep(1);
	}
	return 0;
}
