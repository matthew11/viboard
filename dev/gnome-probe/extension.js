// Diagnostic GNOME Shell extension for Viboard's phase 0 investigation.
// It only observes Shell state (plus manual test methods exposed over D-Bus).
// All results are appended as JSON lines to a log file in the user runtime dir.

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';

import * as Config from 'resource:///org/gnome/shell/misc/config.js';
import * as IBusManager from 'resource:///org/gnome/shell/misc/ibusManager.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS_NAME = 'io.github.matthew11.ViboardProbe';
const OBJECT_PATH = '/io/github/matthew11/ViboardProbe';
const IFACE_XML = `
<node>
  <interface name="io.github.matthew11.ViboardProbe">
    <method name="GetState">
      <arg type="s" direction="out" name="state"/>
    </method>
    <method name="GetLogPath">
      <arg type="s" direction="out" name="path"/>
    </method>
    <method name="TestStrut">
      <arg type="s" direction="in" name="edge"/>
      <arg type="i" direction="in" name="height"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="RemoveTestStrut">
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="MoveWindow">
      <arg type="s" direction="in" name="match"/>
      <arg type="i" direction="in" name="x"/>
      <arg type="i" direction="in" name="y"/>
      <arg type="i" direction="in" name="width"/>
      <arg type="i" direction="in" name="height"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="SetWindowAbove">
      <arg type="s" direction="in" name="match"/>
      <arg type="b" direction="in" name="above"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="StickWindow">
      <arg type="s" direction="in" name="match"/>
      <arg type="b" direction="in" name="sticky"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="TestShellEntry">
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
  </interface>
</node>`;

function safeCall(fn, fallback = null) {
    try {
        const value = fn();
        return value ?? fallback;
    } catch (_e) {
        return fallback;
    }
}

function getLogPath() {
    const override = GLib.getenv('VIBOARD_GNOME_PROBE_LOG');
    if (override)
        return override;

    const runtimeDir = GLib.get_user_runtime_dir();
    if (runtimeDir) {
        return GLib.build_filenamev([
            runtimeDir,
            'viboard-gnome-probe.log',
        ]);
    }
    return GLib.build_filenamev([
        GLib.get_tmp_dir(),
        `viboard-gnome-probe-${GLib.get_user_name()}.log`,
    ]);
}

function appendLogLine(path, line) {
    let previous = '';
    try {
        const [ok, contents] = GLib.file_get_contents(path);
        if (ok)
            previous = new TextDecoder().decode(contents);
    } catch (_e) {
        previous = '';
    }
    // Keep the diagnostic file bounded if it is left enabled for a long time.
    if (previous.length > 4_000_000)
        previous = '';
    GLib.file_set_contents(path, `${previous}${line}\n`);
}

function actorType(actor) {
    if (!actor)
        return null;
    return safeCall(() => actor.constructor.name, 'unknown');
}

function isTextActor(actor) {
    if (!actor)
        return false;
    try {
        if (actor instanceof Clutter.Text)
            return true;
        let current = actor;
        while (current) {
            const name = current.constructor?.name ?? '';
            if (name === 'StEntry' || name === 'StPasswordEntry' ||
                (St.Entry && current instanceof St.Entry))
                return true;
            current = safeCall(() => current.get_parent(), null);
        }
    } catch (_e) {
        return false;
    }
    return false;
}

function rectInfo(rect) {
    if (!rect)
        return null;
    // IBus/Meta.Rectangle expose x/y/width/height; Graphene.Rect uses
    // origin.x/origin.y and size.width/size.height.
    const origin = safeCall(() => rect.origin, null);
    const size = safeCall(() => rect.size, null);
    return {
        x: safeCall(
            () => rect.x ?? origin?.x ?? rect.get_x?.(), null),
        y: safeCall(
            () => rect.y ?? origin?.y ?? rect.get_y?.(), null),
        width: safeCall(
            () => rect.width ?? size?.width ?? rect.get_width?.(), null),
        height: safeCall(
            () => rect.height ?? size?.height ?? rect.get_height?.(), null),
    };
}

function windowInfo(window) {
    if (!window)
        return null;
    const frame = safeCall(() => window.get_frame_rect(), null);
    return {
        id: safeCall(() => window.get_id?.(), null),
        wmClass: safeCall(() => window.get_wm_class(), null),
        wmClassInstance: safeCall(() => window.get_wm_class_instance(), null),
        gtkApplicationId: safeCall(
            () => window.get_gtk_application_id(), null),
        sandboxedAppId: safeCall(() => window.get_sandboxed_app_id(), null),
        title: safeCall(() => window.get_title(), null),
        role: safeCall(() => window.get_role(), null),
        windowType: safeCall(() => window.get_window_type(), null),
        pid: safeCall(() => window.get_pid(), null),
        monitor: safeCall(() => window.get_monitor(), null),
        rect: rectInfo(frame),
        above: safeCall(() => window.is_above?.(), null),
        onAllWorkspaces: safeCall(
            () => window.is_on_all_workspaces?.(), null),
        skipTaskbar: safeCall(() => window.is_skip_taskbar?.(), null),
        minimized: safeCall(
            () => window.get_minimized?.() ?? window.minimized, null),
        hidden: safeCall(() => window.is_hidden?.(), null),
    };
}

function allWindows() {
    const result = [];
    try {
        for (const actor of global.get_window_actors()) {
            const window = actor?.meta_window;
            if (window)
                result.push(window);
        }
    } catch (_e) {
        // Ignore: diagnostics only.
    }
    return result;
}

function monitorList() {
    const layoutMonitors = Main.layoutManager.monitors ?? [];
    const result = layoutMonitors.map((monitor, index) => ({
        index,
        primary: index === Main.layoutManager.primaryIndex,
        x: monitor.x,
        y: monitor.y,
        width: monitor.width,
        height: monitor.height,
        geometryScale: monitor.geometry_scale ?? null,
    }));

    // Meta.Monitor has connector information on newer Shell versions.
    const metaMonitors = safeCall(() => {
        const manager = global.backend.get_monitor_manager();
        return manager.get_monitors?.() ?? [];
    }, []) ?? [];
    for (let i = 0; i < result.length; i++) {
        const metaMonitor = metaMonitors[i];
        if (!metaMonitor)
            continue;
        result[i].connector = safeCall(
            () => metaMonitor.get_connector?.(), null);
        result[i].label = safeCall(
            () => metaMonitor.get_display_name?.(), null);
    }
    return result;
}

function workareaList() {
    const result = [];
    const workspaceManager = global.workspace_manager;
    const workspace = workspaceManager?.get_workspace_by_index(0);
    const count = Main.layoutManager.monitors?.length ?? 0;
    for (let i = 0; i < count; i++) {
        const workarea = safeCall(
            () => workspace?.get_work_area_for_monitor(i), null);
        result.push({monitor: i, workarea: rectInfo(workarea)});
    }
    return result;
}

export default class ViboardProbeExtension extends Extension {
    enable() {
        this._signals = [];
        this._watchedWindows = new Map();
        this._logPath = getLogPath();
        this._strutActor = null;
        this._strutTimeoutId = 0;
        this._strutRemoveTimeoutId = 0;
        this._strutInfo = null;
        this._shellEntryActor = null;
        this._shellEntryTimeoutId = 0;
        this._dbusId = 0;
        this._dbusConnection = null;
        this._busOwnerId = 0;

        this._state = {
            extensionVersion: this.metadata?.version ?? null,
            shellVersion: Config.PACKAGE_VERSION ?? null,
            logPath: this._logPath,
            startedAt: new Date().toISOString(),
            sessionMode: {},
            focus: {},
            ibusFocus: null,
            signalAvailability: {},
            monitors: [],
            workareas: [],
            strutTest: null,
        };

        this._updateSessionMode();
        this._connectSignals();
        this._log('enable', {
            shellVersion: this._state.shellVersion,
            sessionMode: this._state.sessionMode,
            signalAvailability: this._state.signalAvailability,
            monitors: this._state.monitors,
            windows: allWindows().map(windowInfo),
        });
        this._updateFocus('enable');
        this._exportDbus();
    }

    disable() {
        this._log('disable', {
            sessionMode: this._state.sessionMode,
        });
        this._removeStrutTest();
        this._removeShellEntryTest();
        if (this._strutTimeoutId) {
            GLib.source_remove(this._strutTimeoutId);
            this._strutTimeoutId = 0;
        }
        if (this._strutRemoveTimeoutId) {
            GLib.source_remove(this._strutRemoveTimeoutId);
            this._strutRemoveTimeoutId = 0;
        }
        for (const [object, id] of this._signals) {
            try {
                object.disconnect(id);
            } catch (_e) {
                // Object may already be gone.
            }
        }
        this._signals = [];
        this._watchedWindows.clear();
        if (this._dbusConnection && this._dbusId) {
            try {
                this._dbusConnection.unregister_object(this._dbusId);
            } catch (_e) {
                // Ignore cleanup errors.
            }
        }
        this._dbusId = 0;
        this._dbusConnection = null;
        if (this._busOwnerId) {
            Gio.bus_unown_name(this._busOwnerId);
            this._busOwnerId = 0;
        }
        this._strutActor = null;
    }

    _connect(object, signal, callback) {
        if (!object)
            return false;
        try {
            const id = object.connect(signal, callback);
            this._signals.push([object, id]);
            return true;
        } catch (error) {
            this._state.signalAvailability[signal] =
                `error: ${error.message}`;
            return false;
        }
    }

    _connectSignals() {
        const availability = this._state.signalAvailability;

        availability['display.notify::focus-window'] = this._connect(
            global.display, 'notify::focus-window',
            () => this._onFocusWindowChanged());
        availability['display.window-created'] = this._connect(
            global.display, 'window-created',
            (_display, window) => this._onWindowCreated(window));
        availability['stage.notify::key-focus'] = this._connect(
            global.stage, 'notify::key-focus',
            () => this._updateFocus('stage.key-focus'));
        availability['layoutManager.monitors-changed'] = this._connect(
            Main.layoutManager, 'monitors-changed',
            () => this._onMonitorsChanged());
        availability['sessionMode.updated'] = this._connect(
            Main.sessionMode, 'updated',
            () => {
                this._updateSessionMode();
                this._log('session-mode', this._state.sessionMode);
            });

        availability['inputMethod.notify::current-focus'] = this._connect(
            Main.inputMethod, 'notify::current-focus',
            () => this._updateFocus('inputMethod.current-focus'));
        availability['inputMethod.cursor-location-changed'] = this._connect(
            Main.inputMethod, 'cursor-location-changed',
            (_inputMethod, rect) => {
                this._log('inputMethod.cursor-location-changed', {
                    rect: rectInfo(rect),
                    focus: this._focusSnapshot(),
                });
            });
        availability['inputMethod.focus-in'] = this._connect(
            Main.inputMethod, 'focus-in',
            () => this._updateFocus('inputMethod.focus-in'));
        availability['inputMethod.focus-out'] = this._connect(
            Main.inputMethod, 'focus-out',
            () => this._updateFocus('inputMethod.focus-out'));
        availability['inputMethod.panel-state'] = this._connect(
            Main.inputMethod, 'panel-state',
            (_inputMethod, state) => {
                this._log('inputMethod.panel-state', {state});
            });
        availability['inputMethod.surrounding-text-set'] = this._connect(
            Main.inputMethod, 'surrounding-text-set',
            () => {
                this._log('inputMethod.surrounding-text-set', {
                    focus: this._focusSnapshot(),
                });
            });

        const ibusManager = safeCall(() => IBusManager.getIBusManager(), null);
        availability['ibusManager.available'] = ibusManager !== null;
        if (ibusManager) {
            availability['ibusManager.focus-in'] = this._connect(
                ibusManager, 'focus-in',
                () => {
                    this._state.ibusFocus = true;
                    this._log('ibus.focus-in', {
                        focus: this._focusSnapshot(),
                    });
                });
            availability['ibusManager.focus-out'] = this._connect(
                ibusManager, 'focus-out',
                () => {
                    this._state.ibusFocus = false;
                    this._log('ibus.focus-out', {
                        focus: this._focusSnapshot(),
                    });
                });
            availability['ibusManager.set-cursor-location'] = this._connect(
                ibusManager, 'set-cursor-location',
                (_manager, rect) => {
                    this._log('ibus.set-cursor-location', {
                        rect: rectInfo(rect),
                    });
                });
        }

        if (Main.screenShield) {
            availability['screenShield.active-changed'] = this._connect(
                Main.screenShield, 'active-changed',
                () => this._onScreenShieldChanged('active-changed'));
            availability['screenShield.locked-changed'] = this._connect(
                Main.screenShield, 'locked-changed',
                () => this._onScreenShieldChanged('locked-changed'));
        }

        for (const window of allWindows())
            this._watchWindow(window);
    }

    _watchWindow(window) {
        if (!window || this._watchedWindows.has(window))
            return;
        this._watchedWindows.set(window, true);
        this._connect(window, 'notify::title',
            () => this._onWindowChanged(window, 'title'));
        this._connect(window, 'notify::wm-class',
            () => this._onWindowChanged(window, 'wm-class'));
        this._connect(window, 'notify::gtk-application-id',
            () => this._onWindowChanged(window, 'gtk-application-id'));
        this._connect(window, 'unmanaged',
            () => this._onWindowUnmanaged(window));
    }

    _onWindowCreated(window) {
        this._watchWindow(window);
        this._onWindowChanged(window, 'window-created');
    }

    _onWindowChanged(window, reason) {
        this._log('window', {
            reason,
            info: windowInfo(window),
        });
    }

    _onWindowUnmanaged(window) {
        this._log('window', {
            reason: 'unmanaged',
            info: windowInfo(window),
        });
        this._watchedWindows.delete(window);
    }

    _onFocusWindowChanged() {
        const window = global.display.focus_window;
        this._log('display.focus-window', {
            window: windowInfo(window),
            focus: this._focusSnapshot(),
        });
    }

    _onMonitorsChanged() {
        this._updateMonitors();
        this._log('monitors-changed', {
            monitors: this._state.monitors,
            workareas: this._state.workareas,
        });
    }

    _updateMonitors() {
        this._state.monitors = monitorList();
        this._state.workareas = workareaList();
    }

    _updateSessionMode() {
        this._state.sessionMode = {
            currentMode: Main.sessionMode?.currentMode ?? null,
            parentMode: Main.sessionMode?.parentMode ?? null,
            isLocked: Main.sessionMode?.isLocked ?? null,
            hasWindows: Main.sessionMode?.hasWindows ?? null,
            screenShieldActive: safeCall(
                () => Main.screenShield?.active ?? null, null),
            screenShieldLocked: safeCall(
                () => Main.screenShield?.locked ?? null, null),
        };
        this._updateMonitors();
    }

    _onScreenShieldChanged(reason) {
        this._log(`screenShield.${reason}`, {
            active: safeCall(() => Main.screenShield?.active ?? null, null),
            locked: safeCall(() => Main.screenShield?.locked ?? null, null),
            sessionMode: this._state.sessionMode,
        });
    }

    _focusSnapshot() {
        const keyFocus = safeCall(() => global.stage.key_focus, null);
        const currentFocus = safeCall(
            () => Main.inputMethod?.currentFocus ?? null, null);
        return {
            stageKeyFocus: actorType(keyFocus),
            stageTextFocus: isTextActor(keyFocus),
            inputMethodCurrentFocus: actorType(currentFocus),
            inputMethodCurrentFocusText: isTextActor(currentFocus),
            inputMethodHasFocus: currentFocus !== null,
            ibusFocus: this._state.ibusFocus,
            focusWindow: windowInfo(global.display.focus_window),
        };
    }

    _updateFocus(source) {
        const snapshot = this._focusSnapshot();
        this._state.focus = {
            source,
            ...snapshot,
        };
        this._log('focus', this._state.focus);
    }

    _log(kind, details) {
        const entry = {
            ts: new Date().toISOString(),
            kind,
            ...details,
        };
        // Keep the D-Bus state fresh even when events arrive rapidly.
        if (kind === 'monitors-changed') {
            this._state.monitors = details.monitors;
            this._state.workareas = details.workareas;
        }
        try {
            appendLogLine(this._logPath, JSON.stringify(entry));
        } catch (error) {
            console.error(`[viboard-probe] log write failed: ${error.message}`);
        }
    }

    _exportDbus() {
        try {
            const interfaceInfo =
                Gio.DBusNodeInfo.new_for_xml(IFACE_XML).interfaces[0];
            this._busOwnerId = Gio.bus_own_name(
                Gio.BusType.SESSION,
                BUS_NAME,
                Gio.BusNameOwnerFlags.NONE,
                (connection) => {
                    this._dbusConnection = connection;
                    this._dbusId = connection.register_object(
                        OBJECT_PATH,
                        interfaceInfo,
                        (_connection, _sender, _path, _interface,
                            method, parameters, invocation) => {
                            this._handleMethod(method, parameters, invocation);
                        },
                        null,
                        null);
                },
                () => this._log('dbus.name-acquired', {name: BUS_NAME}),
                () => this._log('dbus.name-lost', {name: BUS_NAME}));
        } catch (error) {
            this._log('dbus.export-error', {error: error.message});
        }
    }

    _handleMethod(method, parameters, invocation) {
        try {
            switch (method) {
            case 'GetState':
                this._updateMonitors();
                this._state.focus = this._focusSnapshot();
                this._state.windows = allWindows().map(windowInfo);
                invocation.return_value(
                    GLib.Variant.new('(s)', [JSON.stringify(this._state)]));
                return;
            case 'GetLogPath':
                invocation.return_value(
                    GLib.Variant.new('(s)', [this._logPath]));
                return;
            case 'TestStrut': {
                const [edge, height] = parameters.deepUnpack();
                const result = this._startStrutTest(edge, height);
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            case 'RemoveTestStrut': {
                const result = this._removeStrutTest();
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            case 'MoveWindow': {
                const [match, x, y, width, height] =
                    parameters.deepUnpack();
                const result = this._moveWindow(match, x, y, width, height);
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            case 'SetWindowAbove': {
                const [match, above] = parameters.deepUnpack();
                const result = this._setWindowAbove(match, above);
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            case 'StickWindow': {
                const [match, sticky] = parameters.deepUnpack();
                const result = this._stickWindow(match, sticky);
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            case 'TestShellEntry': {
                const result = this._startShellEntryTest();
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            default:
                invocation.return_value(
                    GLib.Variant.new('(bs)', [false, `unknown method: ${method}`]));
            }
        } catch (error) {
            try {
                invocation.return_value(
                    GLib.Variant.new('(bs)', [false, error.message]));
            } catch (_e) {
                // The method may expect a different signature.
            }
        }
    }

    _lockedGuard() {
        if (Main.sessionMode?.isLocked) {
            return {
                ok: false,
                info: 'diagnostic test methods are disabled in unlock-dialog mode',
            };
        }
        return null;
    }

    _startStrutTest(edge, height) {
        const blocked = this._lockedGuard();
        if (blocked)
            return blocked;
        this._removeStrutTest();
        const side = edge === 'top' ? 'top' : 'bottom';
        const monitor = Main.layoutManager.primaryMonitor;
        if (!monitor)
            return {ok: false, info: 'no primary monitor'};
        const clampedHeight = Math.max(1, Math.min(
            Math.round(height), monitor.height));
        const before = workareaList();
        const actor = new St.Widget({
            name: 'viboard-probe-strut',
            reactive: false,
            can_focus: false,
            opacity: 0,
        });
        Main.layoutManager.addChrome(actor, {
            affectsStruts: true,
            trackFullscreen: false,
        });
        const x = monitor.x;
        const y = side === 'top'
            ? monitor.y
            : monitor.y + monitor.height - clampedHeight;
        actor.set_position(x, y);
        actor.set_size(monitor.width, clampedHeight);
        actor.show();
        this._strutActor = actor;
        const monitorIndex = Main.layoutManager.primaryIndex;
        this._strutInfo = {
            edge: side,
            height: clampedHeight,
            monitorIndex,
            before,
        };
        this._strutTimeoutId = GLib.timeout_add(
            GLib.PRIORITY_DEFAULT, 250, () => {
                this._strutTimeoutId = 0;
                const after = workareaList();
                this._strutInfo.after = after;
                this._state.strutTest = this._strutInfo;
                this._log('strut-test', {
                    action: 'show',
                    ...this._strutInfo,
                    workareas: after,
                });
                return GLib.SOURCE_REMOVE;
            });
        this._log('strut-test-request', {
            action: 'show',
            edge: side,
            height: clampedHeight,
            monitorIndex,
            before,
        });
        return {
            ok: true,
            info: `created ${side} strut actor; height=${clampedHeight}; ` +
                'check log or GetState for workarea changes',
        };
    }

    _startShellEntryTest() {
        const blocked = this._lockedGuard();
        if (blocked)
            return blocked;
        this._removeShellEntryTest();
        try {
            const entry = new St.Entry({
                name: 'viboard-probe-shell-entry',
                hint_text: 'Viboard probe shell entry',
                text: 'probe',
                can_focus: true,
            });
            entry.set_position(80, 80);
            entry.set_size(320, 40);
            Main.layoutManager.addTopChrome(entry);
            entry.show();
            entry.grab_key_focus();
            this._shellEntryActor = entry;
            this._updateFocus('test-shell-entry');
            this._shellEntryTimeoutId = GLib.timeout_add(
                GLib.PRIORITY_DEFAULT, 1800, () => {
                    this._shellEntryTimeoutId = 0;
                    this._removeShellEntryTest();
                    return GLib.SOURCE_REMOVE;
                });
            return {
                ok: true,
                info: 'temporary shell St.Entry focused for 1.8 s',
            };
        } catch (error) {
            return {ok: false, info: error.message};
        }
    }

    _removeShellEntryTest() {
        if (this._shellEntryTimeoutId) {
            GLib.source_remove(this._shellEntryTimeoutId);
            this._shellEntryTimeoutId = 0;
        }
        if (!this._shellEntryActor)
            return;
        try {
            Main.layoutManager.removeChrome(this._shellEntryActor);
            this._shellEntryActor.destroy();
        } catch (_e) {
            // Ignore cleanup errors.
        }
        this._shellEntryActor = null;
        this._updateFocus('test-shell-entry-removed');
    }

    _removeStrutTest() {
        const hadActor = this._strutActor !== null;
        if (this._strutActor !== null) {
            try {
                Main.layoutManager.removeChrome(this._strutActor);
                this._strutActor.destroy();
            } catch (_e) {
                // Ignore cleanup errors.
            }
            this._strutActor = null;
        }
        if (this._strutTimeoutId) {
            GLib.source_remove(this._strutTimeoutId);
            this._strutTimeoutId = 0;
        }
        const info = this._strutInfo;
        this._strutInfo = null;
        this._state.strutTest = null;
        if (hadActor || info) {
            const atRemoval = workareaList();
            this._log('strut-test', {
                action: 'remove',
                previous: info,
                workareas: atRemoval,
            });
            if (this._strutRemoveTimeoutId) {
                GLib.source_remove(this._strutRemoveTimeoutId);
                this._strutRemoveTimeoutId = 0;
            }
            this._strutRemoveTimeoutId = GLib.timeout_add(
                GLib.PRIORITY_DEFAULT, 250, () => {
                    this._strutRemoveTimeoutId = 0;
                    const after = workareaList();
                    this._state.workareas = after;
                    this._log('strut-test', {
                        action: 'remove-settled',
                        workareas: after,
                    });
                    return GLib.SOURCE_REMOVE;
                });
            return {ok: true, info: 'strut actor removed'};
        }
        return {ok: true, info: 'no strut actor was active'};
    }

    _findWindow(match) {
        const needle = String(match ?? '').toLowerCase();
        if (!needle)
            return null;
        for (const window of allWindows()) {
            const fields = [
                safeCall(() => window.get_wm_class(), ''),
                safeCall(() => window.get_wm_class_instance(), ''),
                safeCall(() => window.get_gtk_application_id(), ''),
                safeCall(() => window.get_title(), ''),
            ];
            if (fields.some((field) =>
                String(field ?? '').toLowerCase().includes(needle)))
                return window;
        }
        return null;
    }

    _moveWindow(match, x, y, width, height) {
        const blocked = this._lockedGuard();
        if (blocked)
            return blocked;
        const window = this._findWindow(match);
        if (!window)
            return {ok: false, info: `window not found: ${match}`};
        try {
            if (typeof window.move_resize_frame === 'function') {
                window.move_resize_frame(
                    true, Math.round(x), Math.round(y),
                    Math.round(width), Math.round(height));
            } else if (typeof window.move_frame === 'function') {
                window.move_frame(true, Math.round(x), Math.round(y));
            } else {
                return {ok: false, info: 'Meta.Window has no move method'};
            }
            const info = windowInfo(window);
            this._log('window-test', {
                action: 'move',
                match,
                requested: {x, y, width, height},
                info,
            });
            return {
                ok: true,
                info: JSON.stringify(info),
            };
        } catch (error) {
            return {ok: false, info: error.message};
        }
    }

    _setWindowAbove(match, above) {
        const blocked = this._lockedGuard();
        if (blocked)
            return blocked;
        const window = this._findWindow(match);
        if (!window)
            return {ok: false, info: `window not found: ${match}`};
        try {
            window.make_above();
            if (!above)
                window.unmake_above();
            const info = windowInfo(window);
            this._log('window-test', {
                action: 'above',
                above: Boolean(above),
                info,
            });
            return {ok: true, info: JSON.stringify(info)};
        } catch (error) {
            return {ok: false, info: error.message};
        }
    }

    _stickWindow(match, sticky) {
        const blocked = this._lockedGuard();
        if (blocked)
            return blocked;
        const window = this._findWindow(match);
        if (!window)
            return {ok: false, info: `window not found: ${match}`};
        try {
            if (sticky)
                window.stick();
            else
                window.unstick();
            const info = windowInfo(window);
            this._log('window-test', {
                action: 'stick',
                sticky: Boolean(sticky),
                info,
            });
            return {ok: true, info: JSON.stringify(info)};
        } catch (error) {
            return {ok: false, info: error.message};
        }
    }
}
