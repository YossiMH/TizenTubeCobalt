package dev.yossi.onnkeyguard;

import android.content.SharedPreferences;
import java.lang.reflect.Field;
import java.lang.reflect.InvocationHandler;
import java.lang.reflect.Method;
import java.lang.reflect.Proxy;
import java.util.LinkedHashMap;
import java.util.Map;
import org.json.JSONObject;

/** Executes converted installed DEX methods, with only Android I/O boundaries replaced. */
public final class ProbeScopeRuntimeTest {
    private static final long MORNING = 1795446000159L;
    private static final String OLD = "old-bounded-check";
    private static final String NEW = "new-scheduled-morning";
    private static final String VIDEO = "EP2tuoBV184";
    private static int checks, failures;
    private ProbeScopeRuntimeTest() {}

    private static void check(boolean value, String name) {
        checks++;
        if (!value) { failures++; System.out.println("FAIL " + name); }
    }
    private static Field field(String name) throws Exception {
        Field f = PolicyRuntime.class.getDeclaredField(name); f.setAccessible(true); return f;
    }
    private static Object get(Object target, String name) throws Exception { return field(name).get(target); }
    private static void set(Object target, String name, Object value) throws Exception { field(name).set(target, value); }
    private static Object invoke(Object target, String name, Class<?>[] types, Object... values) throws Exception {
        Method m = PolicyRuntime.class.getDeclaredMethod(name, types); m.setAccessible(true);
        return m.invoke(target, values);
    }
    private static Object allocate() throws Exception {
        Class<?> type = Class.forName("sun.misc.Unsafe");
        Field f = type.getDeclaredField("theUnsafe"); f.setAccessible(true);
        return type.getMethod("allocateInstance", Class.class).invoke(f.get(null), PolicyRuntime.class);
    }
    @SuppressWarnings({"unchecked", "rawtypes"})
    private static Object enumValue(String type, String value) throws Exception {
        return Enum.valueOf((Class)Class.forName("dev.yossi.onnkeyguard.PolicyRuntime$" + type), value);
    }
    private static final class Preferences implements InvocationHandler {
        final Map<String, Object> stored = new LinkedHashMap<>();
        final Map<String, Object> pending = new LinkedHashMap<>();
        int writes;
        final SharedPreferences proxy = (SharedPreferences) Proxy.newProxyInstance(
                SharedPreferences.class.getClassLoader(), new Class<?>[]{SharedPreferences.class}, this);
        final SharedPreferences.Editor editor = (SharedPreferences.Editor) Proxy.newProxyInstance(
                SharedPreferences.Editor.class.getClassLoader(), new Class<?>[]{SharedPreferences.Editor.class}, this);
        @Override public Object invoke(Object ignored, Method method, Object[] args) {
            String name = method.getName();
            if (name.equals("edit")) return editor;
            if (name.equals("putString") || name.equals("putInt")) { pending.put((String)args[0], args[1]); return editor; }
            if (name.equals("apply") || name.equals("commit")) {
                stored.putAll(pending); pending.clear(); writes++; return name.equals("commit") ? Boolean.TRUE : null;
            }
            if (name.equals("getString") || name.equals("getInt")) return stored.getOrDefault(args[0], args[1]);
            if (name.equals("toString")) return "HostPreferences";
            throw new AssertionError("unimplemented Android boundary: " + name);
        }
    }
    private static Object runtime(SessionMode mode, SesameSessionPolicy session, Preferences preferences,
            boolean rollout, boolean observerLive) throws Exception {
        Object runtime = allocate();
        InputObserverPolicy observer = new InputObserverPolicy();
        if (observerLive) observer.observeHealth(InputObserverPolicy.Health.MONITORING,
                InputObserverPolicy.Proof.NATIVE_STATUS, 100000L);
        set(runtime, "session", session); set(runtime, "sessionMode", mode);
        set(runtime, "inputObserver", observer); set(runtime, "preferences", preferences.proxy);
        set(runtime, "rollout", enumValue("Rollout", rollout ? "ENABLED" : "PREPARED"));
        set(runtime, "bootCount", 7); set(runtime, "lastStartResult", "test");
        set(runtime, "lastPersistedTransition", "");
        return runtime;
    }
    private static SesameSessionPolicy session(SesameSessionPolicy.Phase phase, long now, long expires) {
        SesameSessionPolicy p = new SesameSessionPolicy();
        SesameSessionPolicy.Reason reason = phase == SesameSessionPolicy.Phase.PHONE_PAUSED
                ? SesameSessionPolicy.Reason.PHONE_PAUSE : phase == SesameSessionPolicy.Phase.PHONE_STOPPED
                ? SesameSessionPolicy.Reason.PHONE_POWER : phase == SesameSessionPolicy.Phase.COMPLETED
                ? SesameSessionPolicy.Reason.EXPIRED : SesameSessionPolicy.Reason.DAILY_START;
        if (phase != SesameSessionPolicy.Phase.INACTIVE)
            check(p.restore(OLD, VIDEO, phase, expires, 30, null, null, reason, now)
                    != SesameSessionPolicy.RestoreResult.REJECTED, "fixture restored " + phase);
        return p;
    }
    private static String key(SesameSessionPolicy.Snapshot s) { return s.id + "|" + s.phase.name() + "|" + s.expiresAtMs; }
    private static void persist(Object runtime, long now) throws Exception {
        invoke(runtime, "persistSessionTransition", new Class<?>[]{long.class}, now);
    }
    private static JSONObject saved(Object runtime, SesameSessionPolicy session, long now, SessionMode mode) throws Exception {
        Method m = PolicyRuntime.class.getDeclaredMethod("sessionJson", SesameSessionPolicy.Snapshot.class);
        m.setAccessible(true);
        return ((JSONObject)m.invoke(null, session.status(now))).put("session_mode", mode.name().toLowerCase(java.util.Locale.ROOT));
    }
    private static void terminalTransitions() throws Exception {
        for (SessionMode mode : new SessionMode[]{SessionMode.TEST, SessionMode.POWER_PROBE}) {
            for (SesameSessionPolicy.Phase phase : new SesameSessionPolicy.Phase[]{SesameSessionPolicy.Phase.PHONE_STOPPED,
                    SesameSessionPolicy.Phase.COMPLETED, SesameSessionPolicy.Phase.INACTIVE}) {
                SchoolBannerRuntime.policy = null;
                SesameSessionPolicy p = session(phase, MORNING, MORNING + 30000L);
                SesameSessionPolicy.Snapshot before = p.status(MORNING);
                Preferences preferences = new Preferences();
                Object runtime = runtime(mode, p, preferences, true, true);
                set(runtime, "lastPersistedTransition", key(before));
                preferences.stored.put("session_json", saved(runtime, p, MORNING, mode).toString());
                persist(runtime, MORNING);
                String label = mode + "/" + phase;
                check(get(runtime, "sessionMode") == SessionMode.SCHEDULED, label + " retires terminal scope");
                check(preferences.writes == 1, label + " persists mode-only change");
                check(new JSONObject((String)preferences.stored.get("session_json")).getString("session_mode").equals("scheduled"),
                        label + " durable mode scheduled");
                check(p.status(MORNING).id.equals(before.id) && p.status(MORNING).phase == before.phase
                        && p.status(MORNING).reason.equals(before.reason) && p.status(MORNING).expiresAtMs == before.expiresAtMs,
                        label + " preserves canonical receipt");
                check(get(runtime, "lastStartResult").equals("test"), label + " retains diagnostic result");
                persist(runtime, MORNING + 1L);
                check(preferences.writes == 1, label + " no repeated persistence");
            }
        }
    }
    private static void activeScopes() throws Exception {
        for (SessionMode mode : new SessionMode[]{SessionMode.TEST, SessionMode.POWER_PROBE}) {
            for (SesameSessionPolicy.Phase phase : new SesameSessionPolicy.Phase[]{SesameSessionPolicy.Phase.ACTIVE,
                    SesameSessionPolicy.Phase.PHONE_PAUSED}) {
                SchoolBannerRuntime.policy = null;
                SesameSessionPolicy p = session(phase, MORNING, MORNING + 30000L);
                Preferences preferences = new Preferences();
                Object runtime = runtime(mode, p, preferences, true, true);
                set(runtime, "lastPersistedTransition", key(p.status(MORNING)));
                persist(runtime, MORNING);
                check(get(runtime, "sessionMode") == mode, mode + "/" + phase + " retains live bounded scope");
                check(preferences.writes == 0, mode + "/" + phase + " does not dirty unchanged record");
                check(!((SessionMode)get(runtime, "sessionMode")).permitsMediaRecovery(), mode + " cannot launch media");
                persist(runtime, MORNING + 30000L);
                check(get(runtime, "sessionMode") == SessionMode.SCHEDULED, mode + "/" + phase + " retires at actual expiry");
            }
        }
    }
    private static void nextMorning() throws Exception {
        for (SessionMode mode : new SessionMode[]{SessionMode.TEST, SessionMode.POWER_PROBE}) {
            for (boolean rollout : new boolean[]{true, false}) {
                SchoolBannerPolicy banner = new SchoolBannerPolicy();
                check(banner.scheduledStart(NEW, MORNING, MORNING + 300000L, true, MORNING), "fresh signed admission fixture");
                SchoolBannerRuntime.policy = banner;
                Object runtime = runtime(mode, session(SesameSessionPolicy.Phase.PHONE_STOPPED, MORNING, MORNING + 30000L),
                        new Preferences(), rollout, true);
                persist(runtime, MORNING + 1L);
                check(SchoolBannerRuntime.enabled == rollout, mode + " sync keeps rollout authority");
                check(banner.snapshot(MORNING + 1L).phase == (rollout ? SchoolBannerPolicy.Phase.STARTING : SchoolBannerPolicy.Phase.DISMISSED),
                        mode + " fresh morning follows rollout");
                if (rollout) {
                    check(banner.startupWorkAllowed(NEW, MORNING + 2L), mode + " startup work survives old terminal probe");
                    banner.phoneKey(116, 1, MORNING + 3L, MORNING + 3L);
                    persist(runtime, MORNING + 4L);
                    check(banner.snapshot(MORNING + 4L).phase == SchoolBannerPolicy.Phase.DISMISSED, "parent veto stays terminal");
                    check(!banner.scheduledStart("late-retry", MORNING + 5L, MORNING + 300005L, true, MORNING + 5L),
                            "scope retirement cannot clear same-day veto");
                }
            }
        }
        SchoolBannerRuntime.policy = null;
    }
    private static void restoredTerminal() throws Exception {
        for (SessionMode mode : new SessionMode[]{SessionMode.TEST, SessionMode.POWER_PROBE}) {
            long now = System.currentTimeMillis();
            SesameSessionPolicy old = session(SesameSessionPolicy.Phase.PHONE_STOPPED, now, now + 30000L);
            Preferences preferences = new Preferences();
            Object writer = runtime(mode, old, preferences, true, true);
            preferences.stored.put("session_json", saved(writer, old, now, mode).toString());
            preferences.stored.put("session_boot_count", 7);
            Object restored = runtime(SessionMode.SCHEDULED, new SesameSessionPolicy(), preferences, true, true);
            invoke(restored, "restoreSameBootSession", new Class<?>[0]);
            check(get(restored, "sessionMode") == mode, mode + " exact old saved scope loaded");
            persist(restored, now);
            check(get(restored, "sessionMode") == SessionMode.SCHEDULED, mode + " restores scheduled scope before first sync");
            check(((SesameSessionPolicy)get(restored, "session")).status(now).id.equals(OLD), "restore preserves old identity");
            check(new JSONObject((String)preferences.stored.get("session_json")).getString("session_mode").equals("scheduled"),
                    mode + " restored retirement persisted");
        }
    }
    public static void main(String[] args) throws Exception {
        terminalTransitions(); activeScopes(); nextMorning(); restoredTerminal();
        System.out.println("ProbeScopeRuntime: checks=" + checks + " failures=" + failures);
        if (failures != 0) throw new AssertionError("terminal probe scope survived: " + failures);
    }
}
