// GNOME Shell integration bridge for Viboard.
// Provides text-input focus tracking, window-list visibility management and
// the docked panel surface (window placement, workspace strut and resize guide).

import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import St from 'gi://St';

import * as Config from 'resource:///org/gnome/shell/misc/config.js';
import * as IBusManager from 'resource:///org/gnome/shell/misc/ibusManager.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PopupMenu from 'resource:///org/gnome/shell/ui/popupMenu.js';
import * as QuickSettings from 'resource:///org/gnome/shell/ui/quickSettings.js';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';

const BUS_NAME = 'io.github.matthew11.Viboard.Shell';
const OBJECT_PATH = '/io/github/matthew11/Viboard/Shell';
const INTERFACE = 'io.github.matthew11.Viboard.Shell1';
const API_VERSION = 1;
const CONTROL_BUS_NAME = 'io.github.matthew11.Viboard.Control';
const CONTROL_OBJECT_PATH = '/io/github/matthew11/Viboard/Control';
const CONTROL_INTERFACE = 'io.github.matthew11.Viboard.Control1';
const A11Y_APPLICATIONS_SCHEMA = 'org.gnome.desktop.a11y.applications';
const SCREEN_KEYBOARD_ENABLED_KEY = 'screen-keyboard-enabled';
const FOCUS_LOSS_DELAY_MS = 120;
const OWN_WINDOW_SETTLE_MS = 500;
const RESIZE_GUIDE_HEIGHT = 6;
const INTERNAL_CONNECTOR_PREFIXES = ['edp', 'lvds', 'dsi'];
const VIBOARD_APP_ID_PREFIX = 'io.github.matthew11.viboard';
const VIBOARD_TITLES = new Set(['Viboard', 'Options for Viboard']);
const VIBOARD_KEYBOARD_ROLES = new Set([
    'viboard-keyboard',
    'viboard-lockscreen',
]);
const IFACE_XML = `
<node>
  <interface name="io.github.matthew11.Viboard.Shell1">
    <method name="GetState">
      <arg type="s" direction="out" name="state"/>
    </method>
    <method name="GetMonitors">
      <arg type="s" direction="out" name="monitors"/>
    </method>
    <method name="GetActiveMonitor">
      <arg type="s" direction="out" name="connector"/>
    </method>
    <method name="SetDocked">
      <arg type="s" direction="in" name="edge"/>
      <arg type="i" direction="in" name="height"/>
      <arg type="s" direction="in" name="connector"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="ClearDocked">
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="SetKeyboardVisible">
      <arg type="b" direction="in" name="visible"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="SetIndicatorVisible">
      <arg type="b" direction="in" name="visible"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="ShowResizeGuide">
      <arg type="s" direction="in" name="edge"/>
      <arg type="i" direction="in" name="targetHeight"/>
      <arg type="s" direction="in" name="connector"/>
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <method name="HideResizeGuide">
      <arg type="b" direction="out" name="ok"/>
      <arg type="s" direction="out" name="info"/>
    </method>
    <signal name="FocusChanged">
      <arg name="active" type="b"/>
    </signal>
    <signal name="MonitorsChanged"/>
    <signal name="ActiveMonitorChanged">
      <arg name="connector" type="s"/>
    </signal>
    <signal name="ScreenKeyboardChanged">
      <arg name="visible" type="b"/>
    </signal>
  </interface>
</node>`;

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
            current = current.get_parent?.() ?? null;
        }
    } catch (_e) {
        return false;
    }
    return false;
}

function isViboardWindow(window) {
    if (!window)
        return false;
    try {
        const instance = window.get_wm_class_instance?.() ?? '';
        if (typeof instance === 'string' &&
            instance.startsWith(VIBOARD_APP_ID_PREFIX))
            return true;
        const title = window.get_title?.() ?? '';
        if (typeof title === 'string' && VIBOARD_TITLES.has(title))
            return true;
    } catch (_e) {
        // Ignore window property errors.
    }
    return false;
}

export default class ViboardExtension extends Extension {
    enable() {
        this._generation = (this._generation ?? 0) + 1;
        this._enabled = true;
        this._dbusConnection = null;
        this._dbusId = 0;
        this._busOwnerId = 0;
        this._signals = [];
        this._trackedWindows = new Map();
        this._focusTimerId = 0;
        this._ibusFocus = false;
        this._stageTextFocus = false;
        this._inputMethodFocus = false;
        this._ownWindowFocused = false;
        this._ownWindowGrab = false;
        this._ownWindowSettleTimerId = 0;
        this._ownWindowSettleUntil = 0;
        this._emittedActive = false;
        this._panel = null;
        this._panelStrutActor = null;
        this._keyboardVisible = false;
        this._resizeGuide = null;
        this._lastActiveConnector = null;
        this._panelMonitorSignature = '';
        this._panelStrutReservation = null;
        this._monitorBaseOffsets = {};
        this._strutRemovalGraceUntil = 0;
        this._promotedActor = null;
        this._promotedWindow = null;
        this._promotedIndex = -1;
        this._overviewSettled = false;
        this._overviewGrabReleased = false;
        this._overviewGrabReleaseId = 0;
        this._overviewFocusDummy = null;
        this._overviewShellFocus = null;
        this._restoringOverviewFocus = false;
        this._indicatorEnabled = true;
        this._appRunning = false;
        this._controlWatcherId = 0;
        this._indicator = null;
        this._indicatorToggle = null;
        this._indicatorIcon = null;
        this._screenKeyboardSettings = null;
        this._lastScreenKeyboardVisible = false;

        this._connectFocusSignals();
        this._connectWindowTracking();
        this._connectScreenKeyboardSignals();
        this._watchControlName();
        this._stageTextFocus = isTextActor(global.stage.key_focus);
        this._inputMethodFocus = this._hasInputMethodFocus();
        this._emittedActive = this._computeRawFocusActive();
        this._lastActiveConnector = this._getActiveMonitorConnector();
        this._lastScreenKeyboardVisible = this._isScreenKeyboardVisible();
        this._exportDbus(this._generation);
    }

    disable() {
        this._enabled = false;
        this._generation = (this._generation ?? 0) + 1;
        this._cancelOverviewGrabRelease();
        this._restoreKeyboardWindowActor();
        this._destroyOverviewFocusDummy();
        this._destroyIndicator();
        this._unwatchControlName();
        this._cancelFocusLossTimer();
        this._cancelOwnWindowSettle();
        this._destroyResizeGuide();
        this._clearPanelState();
        for (const [object, id] of this._signals) {
            try {
                object.disconnect(id);
            } catch (_e) {
                // Object may already be gone during Shell shutdown/reload.
            }
        }
        this._signals = [];
        for (const [window, record] of this._trackedWindows) {
            for (const [signal, id] of record.signals) {
                try {
                    window.disconnect(id);
                } catch (_e) {
                    // Window may already be unmanaged.
                }
            }
        }
        this._trackedWindows.clear();
        this._ibusFocus = false;
        this._stageTextFocus = false;
        this._inputMethodFocus = false;
        this._ownWindowFocused = false;
        this._ownWindowGrab = false;
        this._ownWindowSettleTimerId = 0;
        this._ownWindowSettleUntil = 0;
        this._emittedActive = false;
        this._panel = null;
        this._panelStrutActor = null;
        this._keyboardVisible = false;
        this._resizeGuide = null;
        this._lastActiveConnector = null;
        this._panelMonitorSignature = '';
        this._panelStrutReservation = null;
        this._monitorBaseOffsets = {};
        this._strutRemovalGraceUntil = 0;
        this._promotedActor = null;
        this._promotedWindow = null;
        this._promotedIndex = -1;
        this._overviewSettled = false;
        this._overviewGrabReleased = false;
        this._overviewGrabReleaseId = 0;
        this._overviewFocusDummy = null;
        this._overviewShellFocus = null;
        this._restoringOverviewFocus = false;
        this._indicatorEnabled = true;
        this._appRunning = false;
        this._controlWatcherId = 0;
        this._indicator = null;
        this._indicatorToggle = null;
        this._indicatorIcon = null;
        this._screenKeyboardSettings = null;
        this._lastScreenKeyboardVisible = false;
        if (this._dbusConnection && this._dbusId) {
            try {
                this._dbusConnection.unregister_object(this._dbusId);
            } catch (_e) {
                // Ignore cleanup errors on reload/shutdown.
            }
        }
        this._dbusId = 0;
        this._dbusConnection = null;
        if (this._busOwnerId) {
            Gio.bus_unown_name(this._busOwnerId);
            this._busOwnerId = 0;
        }
    }

    _connect(object, signal, callback) {
        if (!object)
            return;
        try {
            const id = object.connect(signal, callback);
            this._signals.push([object, id]);
        } catch (error) {
            console.debug(
                `Viboard: could not connect ${signal}: ${error.message}`);
        }
    }

    _connectFocusSignals() {
        this._connect(global.display, 'notify::focus-window',
            () => this._onFocusWindowChanged());
        this._connect(global.display, 'grab-op-begin',
            (_display, window) => this._onWindowGrabChanged(window, true));
        this._connect(global.display, 'grab-op-end',
            (_display, window) => this._onWindowGrabChanged(window, false));
        this._connect(global.stage, 'notify::key-focus',
            () => this._onStageKeyFocusChanged());
        this._connect(global.stage, 'notify::key-focus',
            () => this._onOverviewKeyFocusChanged());
        this._connect(Main.sessionMode, 'updated',
            () => this._onSessionModeUpdated());
        this._connect(Main.layoutManager, 'monitors-changed',
            () => this._onMonitorsChanged());
        this._connect(Main.overview, 'showing',
            () => this._onOverviewShowing());
        this._connect(Main.overview, 'shown',
            () => this._onOverviewShown());
        this._connect(Main.overview, 'hiding',
            () => this._onOverviewHiding());
        this._connect(Main.overview, 'hidden',
            () => this._onOverviewHiding());

        this._connect(Main.inputMethod, 'notify::current-focus',
            () => this._onInputMethodActivity());
        this._connect(Main.inputMethod, 'cursor-location-changed',
            () => this._onInputMethodActivity());
        this._connect(Main.inputMethod, 'surrounding-text-set',
            () => this._onInputMethodActivity());

        let ibusManager = null;
        try {
            ibusManager = IBusManager.getIBusManager?.() ?? null;
        } catch (_e) {
            ibusManager = null;
        }
        if (ibusManager) {
            this._connect(ibusManager, 'focus-in', () => {
                this._ibusFocus = true;
                this._syncFocusState('ibus-focus-in');
            });
            this._connect(ibusManager, 'focus-out', () => {
                this._ibusFocus = false;
                this._inputMethodFocus = this._hasInputMethodFocus();
                this._syncFocusState('ibus-focus-out');
            });
        }
    }

    _connectScreenKeyboardSignals() {
        this._connect(Main.keyboard, 'visibility-changed',
            () => this._emitScreenKeyboardChanged('visibility'));
        try {
            const settings = new Gio.Settings({
                schema_id: A11Y_APPLICATIONS_SCHEMA,
            });
            this._screenKeyboardSettings = settings;
            this._connect(settings,
                `changed::${SCREEN_KEYBOARD_ENABLED_KEY}`,
                () => this._emitScreenKeyboardChanged('setting', true));
        } catch (_e) {
            this._screenKeyboardSettings = null;
        }
    }

    _isScreenKeyboardVisible() {
        try {
            return Boolean(Main.keyboard?.visible);
        } catch (_e) {
            return false;
        }
    }

    _isScreenKeyboardEnabled() {
        try {
            return Boolean(
                this._screenKeyboardSettings?.get_boolean(
                    SCREEN_KEYBOARD_ENABLED_KEY));
        } catch (_e) {
            return false;
        }
    }

    _emitScreenKeyboardChanged(reason, force = false) {
        if (!this._enabled)
            return;
        const visible = this._isScreenKeyboardVisible();
        if (!force && visible === this._lastScreenKeyboardVisible)
            return;
        this._lastScreenKeyboardVisible = visible;
        this._emitSignal('ScreenKeyboardChanged',
            new GLib.Variant('(b)', [visible]));
    }

    _watchControlName() {
        if (this._controlWatcherId)
            return;
        try {
            this._controlWatcherId = Gio.bus_watch_name(
                Gio.BusType.SESSION,
                CONTROL_BUS_NAME,
                Gio.BusNameWatcherFlags.NONE,
                () => this._onControlNameAppeared(),
                () => this._onControlNameVanished());
        } catch (error) {
            console.debug(
                `Viboard: could not watch app control name: ${error.message}`);
            this._controlWatcherId = 0;
        }
    }

    _unwatchControlName() {
        if (this._controlWatcherId) {
            try {
                Gio.bus_unwatch_name(this._controlWatcherId);
            } catch (_e) {
                // Already unwatched during Shell shutdown.
            }
            this._controlWatcherId = 0;
        }
        this._appRunning = false;
    }

    _onControlNameAppeared() {
        this._appRunning = true;
        this._syncIndicator();
    }

    _onControlNameVanished() {
        this._appRunning = false;
        this._syncIndicator();
    }

    _callViboardControl(method) {
        try {
            Gio.DBus.session.call(
                CONTROL_BUS_NAME,
                CONTROL_OBJECT_PATH,
                CONTROL_INTERFACE,
                method,
                null,
                new GLib.VariantType('(b)'),
                Gio.DBusCallFlags.NONE,
                1000,
                null,
                (connection, result) => {
                    try {
                        connection.call_finish(result);
                    } catch (_e) {
                        // The app may exit (Quit) before replying.
                    }
                });
        } catch (error) {
            console.debug(
                `Viboard: control call ${method} failed: ${error.message}`);
        }
    }

    _ensureIndicator() {
        if (this._indicator)
            return true;
        try {
            const quickSettings = Main.panel?.statusArea?.quickSettings;
            if (!quickSettings ||
                typeof quickSettings.addExternalIndicator !== 'function')
                return false;
            const indicator = new QuickSettings.SystemIndicator();
            const icon = new St.Icon({
                icon_name: 'input-keyboard-symbolic',
                style_class: 'system-status-icon',
            });
            indicator.add_child(icon);
            indicator.visible = true;
            const toggle = new QuickSettings.QuickMenuToggle({
                title: 'Viboard',
                iconName: 'input-keyboard-symbolic',
            });
            toggle.menu.setHeader(
                new Gio.ThemedIcon({name: 'input-keyboard-symbolic'}),
                'Viboard',
                'On-screen keyboard');
            const settingsItem = new PopupMenu.PopupMenuItem('Settings');
            settingsItem.connect('activate',
                () => this._callViboardControl('OpenSettings'));
            toggle.menu.addMenuItem(settingsItem);
            toggle.menu.addMenuItem(
                new PopupMenu.PopupSeparatorMenuItem());
            const quitItem = new PopupMenu.PopupMenuItem('Quit Viboard');
            quitItem.connect('activate',
                () => this._callViboardControl('Quit'));
            toggle.menu.addMenuItem(quitItem);
            toggle.connect('clicked',
                () => this._callViboardControl('Toggle'));
            indicator.quickSettingsItems.push(toggle);
            quickSettings.addExternalIndicator(indicator);
            this._indicator = indicator;
            this._indicatorIcon = icon;
            this._indicatorToggle = toggle;
            return true;
        } catch (error) {
            console.debug(
                `Viboard: could not create Quick Settings indicator: ` +
                `${error.message}`);
            this._indicator = null;
            this._indicatorIcon = null;
            this._indicatorToggle = null;
            return false;
        }
    }

    _destroyIndicator() {
        const indicator = this._indicator;
        this._indicator = null;
        this._indicatorIcon = null;
        this._indicatorToggle = null;
        if (!indicator)
            return;
        try {
            for (const item of indicator.quickSettingsItems ?? []) {
                try {
                    item.destroy();
                } catch (_e) {
                    // Item may already be gone.
                }
            }
            indicator.quickSettingsItems = [];
            indicator.destroy();
        } catch (_e) {
            // Indicator may already be gone during Shell shutdown.
        }
    }

    _syncIndicator() {
        const shouldShow = Boolean(
            this._enabled && this._indicatorEnabled && this._appRunning);
        if (!shouldShow) {
            this._destroyIndicator();
            return;
        }
        if (!this._ensureIndicator())
            return;
        try {
            const visible = Boolean(this._keyboardVisible);
            this._indicator.visible = true;
            if (this._indicatorIcon)
                this._indicatorIcon.visible = true;
            if (this._indicatorToggle) {
                this._indicatorToggle.checked = visible;
                this._indicatorToggle.subtitle =
                    visible ? 'Visible' : 'Hidden';
            }
        } catch (_e) {
            // Keep the indicator alive even if its label update fails.
        }
    }

    _connectWindowTracking() {
        this._connect(global.display, 'window-created',
            (_display, window) => this._trackWindow(window));
        try {
            for (const actor of global.get_window_actors()) {
                if (actor?.meta_window)
                    this._trackWindow(actor.meta_window);
            }
        } catch (_e) {
            // Ignore enumeration errors during startup/shutdown.
        }
    }

    _trackWindow(window) {
        if (!window || this._trackedWindows.has(window))
            return;
        const signals = [];
        this._trackedWindows.set(window, {signals});
        const connect = (signal, callback) => {
            try {
                signals.push([signal, window.connect(signal, callback)]);
            } catch (_e) {
                // Property may not exist on this GNOME version.
            }
        };
        const reapply = () => this._applyKeyboardWindowProperties(window);
        connect('notify::title', reapply);
        connect('notify::wm-class', reapply);
        connect('notify::gtk-application-id', reapply);
        connect('notify::skip-taskbar', () => {
            if (this._isViboardKeyboardWindow(window) &&
                !window.is_skip_taskbar?.())
                this._hideKeyboardWindowFromLists(window);
        });
        connect('notify::demands-attention', () => {
            if (this._isViboardKeyboardWindow(window))
                this._unsetDemandsAttention(window);
        });
        connect('unmanaged', () => this._untrackWindow(window));
        this._applyKeyboardWindowProperties(window);
    }

    _untrackWindow(window) {
        const record = this._trackedWindows.get(window);
        if (!record)
            return;
        for (const [signal, id] of record.signals) {
            try {
                window.disconnect(id);
            } catch (_e) {
                // Window may already be gone.
            }
        }
        this._trackedWindows.delete(window);
        if (this._promotedWindow === window) {
            // The promoted actor is owned by the window and is being
            // destroyed with it; just drop the references.
            this._promotedActor = null;
            this._promotedWindow = null;
            this._promotedIndex = -1;
            this._maybeRestoreOverviewModalGrab();
        }
        if (this._panel && this._panel.window === window) {
            this._panel.window = null;
            this._removePanelStrut();
        }
    }

    _isViboardKeyboardWindow(window) {
        if (!window)
            return false;
        try {
            const role = window.get_role?.() ?? '';
            if (typeof role === 'string' && role) {
                if (VIBOARD_KEYBOARD_ROLES.has(role))
                    return true;
                if (role.startsWith('viboard-'))
                    return false;
            }
            const instance = window.get_wm_class_instance?.() ?? '';
            if (typeof instance === 'string' &&
                instance.startsWith(VIBOARD_APP_ID_PREFIX)) {
                const title = window.get_title?.() ?? '';
                return title === 'Viboard';
            }
        } catch (_e) {
            // Ignore window property errors.
        }
        return false;
    }

    _applyKeyboardWindowProperties(window) {
        if (!this._isViboardKeyboardWindow(window))
            return;
        this._hideKeyboardWindowFromLists(window);
        this._unsetDemandsAttention(window);
        try {
            window.make_above?.();
            window.stick?.();
        } catch (_e) {
            // Keep the client-side hints if mutter refuses a change.
        }
        if (this._panel) {
            if (!this._panel.window)
                this._panel.window = window;
            if (this._panel.window === window) {
                this._applyPanelWindowGeometry();
                this._syncPanelStrut();
            }
        }
        this._syncKeyboardOverviewLayer();
    }

    _hideKeyboardWindowFromLists(window) {
        try {
            window.hide_from_window_list?.();
        } catch (_e) {
            // Ignore window manager errors.
        }
    }

    _unsetDemandsAttention(window) {
        try {
            if (window.demands_attention)
                window.unset_demands_attention?.();
        } catch (_e) {
            // Ignore window manager errors.
        }
    }

    _rawMonitorList() {
        const layoutMonitors = Main.layoutManager.monitors ?? [];
        let metaMonitors = [];
        try {
            metaMonitors =
                global.backend.get_monitor_manager().get_monitors?.() ?? [];
        } catch (_e) {
            metaMonitors = [];
        }
        let workspace = null;
        try {
            workspace = global.workspace_manager?.get_workspace_by_index(0);
        } catch (_e) {
            workspace = null;
        }
        return layoutMonitors.map((monitor, index) => {
            const metaMonitor = metaMonitors[index] ?? null;
            let connector = null;
            let label = null;
            try {
                connector = metaMonitor?.get_connector?.() ?? null;
                label = metaMonitor?.get_display_name?.() ?? null;
            } catch (_e) {
                connector = null;
                label = null;
            }
            const fallbackConnector = `monitor-${index}`;
            const resolvedConnector = connector || fallbackConnector;
            let workarea = {
                x: monitor.x, y: monitor.y,
                width: monitor.width, height: monitor.height,
            };
            try {
                const rect = workspace?.get_work_area_for_monitor(index);
                if (rect)
                    workarea = {
                        x: rect.x, y: rect.y,
                        width: rect.width, height: rect.height,
                    };
            } catch (_e) {
                // Keep monitor geometry as workarea fallback.
            }
            return {
                index,
                connector: resolvedConnector,
                label: label || resolvedConnector,
                x: monitor.x,
                y: monitor.y,
                width: monitor.width,
                height: monitor.height,
                scale: monitor.geometry_scale ?? 1,
                primary: index === Main.layoutManager.primaryIndex,
                builtin: INTERNAL_CONNECTOR_PREFIXES.some(prefix =>
                    resolvedConnector.toLowerCase().startsWith(prefix)),
                workarea,
            };
        });
    }

    _shellOffsetsForMonitor(monitor) {
        const connector = monitor.connector;
        const reserved = this._panelStrutReservation;
        const cached = this._monitorBaseOffsets[connector];
        if (
            cached && reserved && reserved.connector === connector
        )
            return cached;
        if (cached) {
            const graceUntil = this._strutRemovalGraceUntil ?? 0;
            if (GLib.get_monotonic_time() < graceUntil)
                return cached;
            const raw = monitor.workarea;
            const computed = {
                top: Math.max(0, raw.y - monitor.y),
                left: Math.max(0, raw.x - monitor.x),
                right: Math.max(
                    0,
                    (monitor.x + monitor.width) -
                        (raw.x + raw.width)),
                bottom: Math.max(
                    0,
                    (monitor.y + monitor.height) -
                        (raw.y + raw.height)),
            };
            this._monitorBaseOffsets[connector] = computed;
            return computed;
        }
        const rawWorkarea = monitor.workarea;
        let workarea = {
            x: rawWorkarea.x,
            y: rawWorkarea.y,
            width: rawWorkarea.width,
            height: rawWorkarea.height,
        };
        if (reserved && reserved.connector === connector) {
            if (reserved.edge === 'bottom') {
                const bottom = Math.min(
                    monitor.y + monitor.height,
                    workarea.y + workarea.height + reserved.amount);
                workarea.height = Math.max(1, bottom - workarea.y);
            } else {
                const top = Math.max(monitor.y, workarea.y - reserved.amount);
                workarea.height = Math.max(
                    1, (workarea.y + workarea.height) - top);
                workarea.y = top;
            }
        }
        const offsets = {
            top: Math.max(0, workarea.y - monitor.y),
            left: Math.max(0, workarea.x - monitor.x),
            right: Math.max(
                0,
                (monitor.x + monitor.width) -
                    (workarea.x + workarea.width)),
            bottom: Math.max(
                0,
                (monitor.y + monitor.height) -
                    (workarea.y + workarea.height)),
        };
        this._monitorBaseOffsets[connector] = offsets;
        return offsets;
    }

    _baseWorkareaForMonitor(monitor) {
        const offsets = this._shellOffsetsForMonitor(monitor);
        const left = Math.max(0, offsets.left ?? 0);
        const right = Math.max(0, offsets.right ?? 0);
        const top = Math.max(0, offsets.top ?? 0);
        const bottom = Math.max(0, offsets.bottom ?? 0);
        return {
            x: monitor.x + left,
            y: monitor.y + top,
            width: Math.max(1, monitor.width - left - right),
            height: Math.max(1, monitor.height - top - bottom),
        };
    }

    _monitorList() {
        return this._rawMonitorList().map(monitor => ({
            ...monitor,
            workarea: this._baseWorkareaForMonitor(monitor),
        }));
    }

    _monitorForConnector(connector) {
        const monitors = this._monitorList();
        if (!monitors.length)
            return null;
        if (connector) {
            const match = monitors.find(
                monitor => monitor.connector === connector);
            if (match)
                return match;
        }
        return monitors.find(monitor => monitor.primary) ?? monitors[0];
    }

    _getActiveMonitorConnector() {
        let monitorIndex = null;
        try {
            const focusWindow = global.display.focus_window;
            if (focusWindow)
                monitorIndex = focusWindow.get_monitor();
        } catch (_e) {
            monitorIndex = null;
        }
        const monitors = this._monitorList();
        if (!monitors.length)
            return '';
        if (monitorIndex !== null) {
            const match = monitors.find(
                monitor => monitor.index === monitorIndex);
            if (match)
                return match.connector;
        }
        const primary = monitors.find(monitor => monitor.primary);
        return (primary ?? monitors[0]).connector;
    }

    _emitSignal(signalName, variant = null) {
        const connection = this._dbusConnection;
        if (!connection || !this._enabled)
            return;
        try {
            connection.emit_signal(
                null, OBJECT_PATH, INTERFACE, signalName, variant);
        } catch (error) {
            console.debug(
                `Viboard: ${signalName} signal failed: ${error.message}`);
        }
    }

    _emitActiveMonitorChanged() {
        const connector = this._getActiveMonitorConnector();
        if (connector === this._lastActiveConnector)
            return;
        this._lastActiveConnector = connector;
        this._emitSignal(
            'ActiveMonitorChanged',
            new GLib.Variant('(s)', [connector]));
    }

    _onMonitorsChanged() {
        this._lastActiveConnector = this._getActiveMonitorConnector();
        this._emitSignal('MonitorsChanged', null);
        // Connector geometry (resolution, scale, position) can change on
        // hotplug; recompute the base workarea instead of reusing old offsets.
        this._monitorBaseOffsets = {};
        if (this._panel)
            this._applyPanelWindowGeometry();
        this._syncPanelStrut();
        this._panelMonitorSignature = '';
    }

    _findKeyboardWindow() {
        let fallback = null;
        for (const window of this._trackedWindows.keys()) {
            if (!this._isViboardKeyboardWindow(window))
                continue;
            let role = '';
            try {
                role = window.get_role?.() ?? '';
            } catch (_e) {
                role = '';
            }
            if (role === 'viboard-keyboard')
                return window;
            if (role === 'viboard-lockscreen')
                continue;
            if (!fallback)
                fallback = window;
        }
        return fallback;
    }

    _applyPanelWindowGeometry() {
        const panel = this._panel;
        if (!panel)
            return false;
        if (!panel.window)
            panel.window = this._findKeyboardWindow();
        const window = panel.window;
        if (!window)
            return false;
        const monitor = this._monitorForConnector(panel.connector);
        if (!monitor)
            return false;
        const workarea = this._baseWorkareaForMonitor(monitor);
        const height = Math.max(
            1, Math.min(panel.height, workarea.height || monitor.height));
        const x = workarea.x;
        const width = Math.max(1, workarea.width || monitor.width);
        const y = panel.edge === 'top'
            ? workarea.y
            : workarea.y + (workarea.height || monitor.height) - height;
        panel.connector = monitor.connector;
        panel.geometry = {x, y, width, height};
        try {
            window.move_resize_frame(true, x, y, width, height);
        } catch (_error) {
            // Geometry is applied again when the window maps or moves.
        }
        return true;
    }

    _syncPanelStrut() {
        const panel = this._panel;
        if (!panel || !panel.window || !this._keyboardVisible) {
            this._removePanelStrut();
            return;
        }
        const monitor = this._monitorForConnector(panel.connector);
        if (!monitor || monitor.width <= 0 || monitor.height <= 0) {
            this._removePanelStrut();
            return;
        }
        const workarea = this._baseWorkareaForMonitor(monitor);
        const panelHeight = Math.max(
            1, Math.min(panel.height, workarea.height || monitor.height));
        let strutHeight = panelHeight;
        if (panel.edge === 'top') {
            strutHeight += Math.max(0, workarea.y - monitor.y);
        } else {
            strutHeight += Math.max(
                0,
                (monitor.y + monitor.height) -
                    (workarea.y + workarea.height));
        }
        const x = monitor.x;
        const width = monitor.width;
        const y = panel.edge === 'top'
            ? monitor.y
            : monitor.y + monitor.height - strutHeight;
        let actor = this._panelStrutActor;
        if (!actor) {
            actor = new St.Widget({
                name: 'viboard-panel-strut',
                reactive: false,
                can_focus: false,
                track_hover: false,
                opacity: 0,
            });
            Main.layoutManager.addChrome(actor, {
                affectsStruts: true,
                trackFullscreen: false,
            });
            this._panelStrutActor = actor;
        }
        actor.set_position(Math.round(x), Math.round(y));
        actor.set_size(Math.round(width), Math.round(strutHeight));
        actor.show();
        this._panelStrutReservation = {
            connector: monitor.connector,
            edge: panel.edge,
            amount: panelHeight,
        };
    }

    _removePanelStrut() {
        const actor = this._panelStrutActor;
        if (!actor) {
            this._panelStrutReservation = null;
            return;
        }
        try {
            Main.layoutManager.removeChrome(actor);
            actor.destroy();
        } catch (_e) {
            // Actor may already be gone during Shell shutdown.
        }
        this._panelStrutActor = null;
        this._panelStrutReservation = null;
        this._strutRemovalGraceUntil =
            GLib.get_monotonic_time() + 500000;
    }

    _clearPanelState() {
        this._destroyResizeGuide();
        this._removePanelStrut();
        this._panel = null;
        this._panelMonitorSignature = '';
    }

    _isOverviewOpen() {
        try {
            return Boolean(Main.overview?.visible);
        } catch (_e) {
            return false;
        }
    }

    _onOverviewShowing() {
        this._overviewSettled = false;
        this._overviewShellFocus = null;
        this._syncKeyboardOverviewLayer();
    }

    _onOverviewShown() {
        this._overviewSettled = true;
        this._syncKeyboardOverviewLayer();
    }

    _onOverviewHiding() {
        this._overviewSettled = false;
        this._cancelOverviewGrabRelease();
        this._overviewGrabReleased = false;
        this._overviewShellFocus = null;
        this._clearOverviewFocusDummyIfFocused();
        this._restoreKeyboardWindowActor();
        this._destroyOverviewFocusDummy();
    }

    _onOverviewKeyFocusChanged() {
        if (this._restoringOverviewFocus || !this._overviewGrabReleased ||
            !this._overviewSettled || !this._promotedActor)
            return;
        const current = global.stage.get_key_focus?.() ?? null;
        if (current) {
            this._overviewShellFocus = current;
            return;
        }
        // Focusing a non-DOCK X11 window (for example Viboard's floating
        // window) calls meta_window_focus(), which clears the Clutter stage
        // key focus while no stage grab is active. Restore the Shell focus so
        // Viboard's uinput keys keep reaching the overview search entry.
        let desired = this._overviewShellFocus;
        if (!desired && this._overviewFocusDummy)
            desired = this._overviewFocusDummy;
        if (!desired)
            desired = this._ensureOverviewFocusDummy();
        if (!desired)
            return;
        this._restoringOverviewFocus = true;
        try {
            global.stage.set_key_focus?.(desired);
        } catch (_e) {
            // Focus actor may already be destroyed.
        } finally {
            this._restoringOverviewFocus = false;
        }
    }

    _cancelOverviewGrabRelease() {
        if (this._overviewGrabReleaseId) {
            GLib.source_remove(this._overviewGrabReleaseId);
            this._overviewGrabReleaseId = 0;
        }
    }

    _ensureOverviewFocusDummy() {
        if (this._overviewFocusDummy)
            return this._overviewFocusDummy;
        try {
            const dummy = new St.Widget({
                name: 'viboard-overview-focus-holder',
                reactive: false,
                can_focus: true,
                track_hover: false,
                width: 0,
                height: 0,
                opacity: 0,
            });
            Main.layoutManager.uiGroup.add_child(dummy);
            dummy.show();
            this._overviewFocusDummy = dummy;
        } catch (error) {
            console.debug(
                `Viboard: could not create overview focus holder: ` +
                `${error.message}`);
            this._overviewFocusDummy = null;
        }
        return this._overviewFocusDummy;
    }

    _clearOverviewFocusDummyIfFocused() {
        const dummy = this._overviewFocusDummy;
        if (!dummy)
            return;
        try {
            if (global.stage.get_key_focus?.() === dummy)
                global.stage.set_key_focus(null);
        } catch (_e) {
            // Ignore focus cleanup errors.
        }
    }

    _destroyOverviewFocusDummy() {
        const dummy = this._overviewFocusDummy;
        if (!dummy)
            return;
        this._clearOverviewFocusDummyIfFocused();
        if (this._overviewShellFocus === dummy)
            this._overviewShellFocus = null;
        this._overviewFocusDummy = null;
        try {
            const parent = dummy.get_parent?.();
            if (parent)
                parent.remove_child(dummy);
            dummy.destroy();
        } catch (_e) {
            // Actor may already be gone during Shell shutdown.
        }
    }

    _scheduleOverviewModalGrabRelease() {
        if (this._overviewGrabReleased || this._overviewGrabReleaseId)
            return;
        this._overviewGrabReleaseId = GLib.idle_add(
            GLib.PRIORITY_DEFAULT_IDLE, () => {
                this._overviewGrabReleaseId = 0;
                if (this._enabled && this._overviewSettled &&
                    this._promotedActor)
                    this._releaseOverviewModalGrab();
                return GLib.SOURCE_REMOVE;
            });
    }

    _releaseOverviewModalGrab() {
        if (this._overviewGrabReleased)
            return;
        const overview = Main.overview;
        try {
            if (!overview?._modal || !overview?._grab)
                return;
            const focusBefore = global.stage.get_key_focus?.() ?? null;
            const grab = overview._grab;
            Main.popModal(grab);
            overview._grab = false;
            overview._modal = false;
            this._overviewGrabReleased = true;
            if (focusBefore) {
                this._overviewShellFocus = focusBefore;
                global.stage.set_key_focus(focusBefore);
            } else {
                const dummy = this._ensureOverviewFocusDummy();
                this._overviewShellFocus = dummy;
                if (dummy)
                    global.stage.set_key_focus(dummy);
            }
        } catch (error) {
            console.debug(
                `Viboard: could not release overview grab: ` +
                `${error.message}`);
        }
    }

    _maybeRestoreOverviewModalGrab() {
        if (!this._overviewGrabReleased)
            return;
        this._overviewGrabReleased = false;
        const overview = Main.overview;
        if (!overview || !this._overviewSettled ||
            !overview._shown || !overview.visible || overview._modal ||
            overview._animationInProgress) {
            this._overviewShellFocus = null;
            this._clearOverviewFocusDummyIfFocused();
            return;
        }
        if (Main.modalCount > 0) {
            this._overviewShellFocus = null;
            this._clearOverviewFocusDummyIfFocused();
            return;
        }
        try {
            const dummy = this._overviewFocusDummy;
            const focusBefore = global.stage.get_key_focus?.() ?? null;
            if (dummy && focusBefore === dummy) {
                global.stage.set_key_focus(null);
            } else if (focusBefore) {
                // Push with a clean focus stack, then restore the active
                // search entry focus on top of the overview modal.
                global.stage.set_key_focus(null);
            }
            const grab = Main.pushModal(global.stage, {
                actionMode: Shell.ActionMode.OVERVIEW,
            });
            if (grab) {
                overview._grab = grab;
                overview._modal = true;
                this._overviewShellFocus = null;
                if (focusBefore && focusBefore !== dummy)
                    global.stage.set_key_focus(focusBefore);
            }
        } catch (error) {
            console.debug(
                `Viboard: could not restore overview grab: ` +
                `${error.message}`);
        }
    }

    _windowActorFor(window) {
        if (!window)
            return null;
        try {
            const actor = window.get_compositor_private?.();
            if (actor)
                return actor;
        } catch (_e) {
            // Fall through to the stage window actor list.
        }
        try {
            for (const actor of global.get_window_actors()) {
                if (actor?.meta_window === window)
                    return actor;
            }
        } catch (_e) {
            // Ignore enumeration errors during shutdown.
        }
        return null;
    }

    _syncKeyboardOverviewLayer() {
        const shouldPromote = Boolean(
            this._enabled &&
            this._keyboardVisible &&
            !Main.sessionMode?.isLocked &&
            this._isOverviewOpen());
        if (!shouldPromote) {
            this._restoreKeyboardWindowActor();
            return;
        }
        const window = this._panel?.window ?? this._findKeyboardWindow();
        if (!window) {
            this._restoreKeyboardWindowActor();
            return;
        }
        const actor = this._windowActorFor(window);
        if (!actor) {
            this._restoreKeyboardWindowActor();
            return;
        }
        if (this._promotedActor === actor && this._promotedWindow === window) {
            this._maybeScheduleOverviewGrabRelease();
            return;
        }
        this._restoreKeyboardWindowActor();
        const parent = actor.get_parent?.() ?? null;
        if (!parent || parent === Main.layoutManager.uiGroup)
            return;
        try {
            const children = parent.get_children?.() ?? [];
            this._promotedIndex = children.indexOf(actor);
            parent.remove_child(actor);
            Main.layoutManager.uiGroup.add_child(actor);
            Main.layoutManager.uiGroup.set_child_above_sibling(
                actor, Main.layoutManager.overviewGroup);
            this._promotedActor = actor;
            this._promotedWindow = window;
            this._maybeScheduleOverviewGrabRelease();
        } catch (error) {
            console.debug(
                `Viboard: could not promote keyboard above overview: ` +
                `${error.message}`);
            this._promotedActor = null;
            this._promotedWindow = null;
            this._promotedIndex = -1;
        }
    }

    _maybeScheduleOverviewGrabRelease() {
        if (!this._overviewSettled || !this._promotedActor)
            return;
        // The overview pushes its own modal grab again right after the
        // "shown" signal, so release it from an idle callback once that
        // completed. Without this the Shell consumes pointer events in the
        // overview and never forwards them to the keyboard window.
        this._scheduleOverviewModalGrabRelease();
    }

    _restoreKeyboardWindowActor() {
        const actor = this._promotedActor;
        const index = this._promotedIndex;
        this._promotedActor = null;
        this._promotedWindow = null;
        this._promotedIndex = -1;
        this._cancelOverviewGrabRelease();
        if (!actor) {
            this._maybeRestoreOverviewModalGrab();
            return;
        }
        try {
            const parent = actor.get_parent?.();
            if (parent === Main.layoutManager.uiGroup)
                parent.remove_child(actor);
        } catch (_e) {
            // Actor may already be gone.
        }
        try {
            const children = global.window_group.get_children?.() ?? [];
            if (!children.includes(actor))
                global.window_group.add_child(actor);
            const count = global.window_group.get_n_children?.() ?? 0;
            if (index >= 0 && count > 0) {
                global.window_group.set_child_at_index(
                    actor, Math.min(index, count - 1));
            }
        } catch (_e) {
            // Window group may be gone during Shell shutdown.
        }
        this._maybeRestoreOverviewModalGrab();
    }

    _destroyResizeGuide() {
        const guide = this._resizeGuide;
        if (!guide)
            return;
        try {
            Main.layoutManager.removeChrome(guide);
        } catch (_e) {
            // Ignore cleanup errors.
        }
        try {
            guide.destroy();
        } catch (_e) {
            // Ignore cleanup errors.
        }
        this._resizeGuide = null;
    }

    _showResizeGuide(edge, targetHeight, connector) {
        const side = edge === 'top' ? 'top' : 'bottom';
        const monitor = this._monitorForConnector(connector);
        if (!monitor)
            return false;
        const workarea = this._baseWorkareaForMonitor(monitor);
        const height = Math.max(
            1, Math.min(
                Math.round(targetHeight),
                workarea.height || monitor.height));
        const innerEdgeY = side === 'top'
            ? workarea.y + height
            : workarea.y + (workarea.height || monitor.height) - height;
        const y = Math.round(innerEdgeY - RESIZE_GUIDE_HEIGHT / 2);
        const x = Math.round(monitor.x);
        const width = Math.round(monitor.width);
        let guide = this._resizeGuide;
        if (!guide) {
            guide = new St.DrawingArea({
                name: 'viboard-resize-guide',
                reactive: false,
                can_focus: false,
                track_hover: false,
            });
            guide.connect('repaint', area => {
                const cr = area.get_context();
                const w = area.width;
                const h = area.height;
                if (w <= 0 || h <= 0)
                    return;
                cr.setSourceRGBA(0.04, 0.06, 0.09, 1.0);
                cr.rectangle(0, 0, w, h);
                cr.fill();
                if (h > 2) {
                    cr.setSourceRGBA(0.24, 0.82, 1.0, 1.0);
                    cr.rectangle(0, 1, w, h - 2);
                    cr.fill();
                }
            });
            Main.layoutManager.addTopChrome(guide, {
                trackFullscreen: false,
            });
            this._resizeGuide = guide;
        }
        guide.set_position(x, y);
        guide.set_size(Math.max(1, width), RESIZE_GUIDE_HEIGHT);
        guide.show();
        guide.queue_repaint();
        return true;
    }

    _hasInputMethodFocus() {
        try {
            return Main.inputMethod?.currentFocus != null;
        } catch (_e) {
            return false;
        }
    }

    _computeRawFocusActive() {
        if (Main.sessionMode?.isLocked)
            return false;
        return Boolean(
            this._stageTextFocus || this._ibusFocus ||
            this._inputMethodFocus);
    }

    _isOwnWindow(window) {
        if (!window)
            return false;
        return isViboardWindow(window) ||
            this._isViboardKeyboardWindow(window);
    }

    _ownWindowInteractionActive() {
        if (this._ownWindowGrab)
            return true;
        return this._ownWindowSettleUntil > 0 &&
            GLib.get_monotonic_time() < this._ownWindowSettleUntil;
    }

    _cancelOwnWindowSettle() {
        if (this._ownWindowSettleTimerId) {
            GLib.source_remove(this._ownWindowSettleTimerId);
            this._ownWindowSettleTimerId = 0;
        }
        this._ownWindowSettleUntil = 0;
    }

    _scheduleOwnWindowSettle() {
        this._cancelOwnWindowSettle();
        this._ownWindowSettleUntil =
            GLib.get_monotonic_time() + OWN_WINDOW_SETTLE_MS * 1000;
        this._ownWindowSettleTimerId = GLib.timeout_add(
            GLib.PRIORITY_DEFAULT, OWN_WINDOW_SETTLE_MS, () => {
                this._ownWindowSettleTimerId = 0;
                this._ownWindowSettleUntil = 0;
                this._syncFocusState('own-window-grab-end');
                return GLib.SOURCE_REMOVE;
            });
    }

    _onWindowGrabChanged(window, began) {
        if (!this._enabled || !this._isOwnWindow(window))
            return;
        if (began) {
            this._cancelOwnWindowSettle();
            this._ownWindowGrab = true;
            this._cancelFocusLossTimer();
            if (!Main.sessionMode?.isLocked && Boolean(this._keyboardVisible) &&
                !this._emittedActive) {
                // A compositor grab (moving/resizing our own window) can
                // briefly clear text focus before Mutter reports focus on the
                // grabbed window. Keep the keyboard shown while the grab is
                // active instead of treating it as a real focus loss.
                this._setFocusActive(true, 'own-window-grab');
            }
            return;
        }
        if (!this._ownWindowGrab)
            return;
        this._ownWindowGrab = false;
        this._scheduleOwnWindowSettle();
    }

    _onFocusWindowChanged() {
        this._emitActiveMonitorChanged();
        const window = global.display.focus_window;
        if (isViboardWindow(window)) {
            // Viboard's own windows and dialogs must not hide the keyboard.
            this._ownWindowFocused = true;
            this._cancelFocusLossTimer();
            return;
        }
        this._ownWindowFocused = false;
        if (!window && !this._stageTextFocus) {
            this._ibusFocus = false;
            this._inputMethodFocus = false;
        } else {
            this._inputMethodFocus = this._hasInputMethodFocus();
        }
        this._syncFocusState('focus-window');
    }

    _onStageKeyFocusChanged() {
        this._stageTextFocus = isTextActor(global.stage.key_focus);
        this._syncFocusState('stage-key-focus');
    }

    _onInputMethodActivity() {
        const focused = this._hasInputMethodFocus();
        if (focused === this._inputMethodFocus)
            return;
        this._inputMethodFocus = focused;
        this._syncFocusState('input-method');
    }

    _onSessionModeUpdated() {
        if (Main.sessionMode?.isLocked) {
            this._cancelFocusLossTimer();
            this._cancelOwnWindowSettle();
            this._ownWindowGrab = false;
            this._ownWindowFocused = false;
            this._setFocusActive(false, 'session-locked');
            return;
        }
        this._inputMethodFocus = this._hasInputMethodFocus();
        this._syncFocusState('session-mode');
    }

    _syncFocusState(reason) {
        if (!this._enabled)
            return;
        if (Main.sessionMode?.isLocked) {
            this._cancelFocusLossTimer();
            this._setFocusActive(false, reason);
            return;
        }
        if (this._ownWindowFocused || this._ownWindowInteractionActive()) {
            this._cancelFocusLossTimer();
            return;
        }
        if (this._computeRawFocusActive()) {
            this._cancelFocusLossTimer();
            this._setFocusActive(true, reason);
            return;
        }
        if (!this._emittedActive) {
            this._cancelFocusLossTimer();
            return;
        }
        if (this._focusTimerId === 0) {
            this._focusTimerId = GLib.timeout_add(
                GLib.PRIORITY_DEFAULT, FOCUS_LOSS_DELAY_MS, () => {
                    this._focusTimerId = 0;
                    if (!this._enabled || this._ownWindowFocused ||
                        this._ownWindowInteractionActive() ||
                        Main.sessionMode?.isLocked)
                        return GLib.SOURCE_REMOVE;
                    if (!this._computeRawFocusActive())
                        this._setFocusActive(false, 'focus-loss');
                    return GLib.SOURCE_REMOVE;
                });
        }
    }

    _cancelFocusLossTimer() {
        if (this._focusTimerId) {
            GLib.source_remove(this._focusTimerId);
            this._focusTimerId = 0;
        }
    }

    _setFocusActive(active, _reason) {
        const next = Boolean(active);
        if (next === this._emittedActive)
            return;
        this._emittedActive = next;
        this._emitFocusChanged(next);
    }

    _emitFocusChanged(active) {
        const connection = this._dbusConnection;
        if (!connection || !this._enabled)
            return;
        try {
            connection.emit_signal(
                null,
                OBJECT_PATH,
                INTERFACE,
                'FocusChanged',
                new GLib.Variant('(b)', [Boolean(active)]));
        } catch (error) {
            console.debug(`Viboard: FocusChanged signal failed: ${error.message}`);
        }
    }

    _buildState() {
        return {
            apiVersion: API_VERSION,
            extensionVersion: this.metadata?.version ?? 0,
            shellVersion: Config.PACKAGE_VERSION ?? '',
            sessionMode: {
                currentMode: Main.sessionMode?.currentMode ?? null,
                parentMode: Main.sessionMode?.parentMode ?? null,
                isLocked: Main.sessionMode?.isLocked ?? null,
            },
            capabilities: [
                'focus_reporting',
                'window_management',
                'panel_docking',
                'keyboard_visibility_sync',
                'shell_indicator',
            ],
            focus: {
                active: Boolean(this._emittedActive),
                locked: Boolean(Main.sessionMode?.isLocked),
            },
            screenKeyboard: {
                visible: this._isScreenKeyboardVisible(),
                enabled: this._isScreenKeyboardEnabled(),
            },
            indicator: {
                enabled: Boolean(this._indicatorEnabled),
                appRunning: Boolean(this._appRunning),
                visible: Boolean(this._indicator),
                keyboardVisible: Boolean(this._keyboardVisible),
            },
            monitors: this._monitorList(),
            panel: this._panel ? {
                edge: this._panel.edge,
                height: this._panel.height,
                connector: this._panel.connector,
                visible: Boolean(this._keyboardVisible),
                strut: Boolean(this._panelStrutActor),
                windowFound: Boolean(this._findKeyboardWindow()),
                geometry: this._panel.geometry ?? null,
            } : null,
        };
    }

    _exportDbus(generation) {
        try {
            const interfaceInfo =
                Gio.DBusNodeInfo.new_for_xml(IFACE_XML).interfaces[0];
            this._busOwnerId = Gio.bus_own_name(
                Gio.BusType.SESSION,
                BUS_NAME,
                Gio.BusNameOwnerFlags.NONE,
                (connection) => {
                    if (!this._enabled || generation !== this._generation)
                        return;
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
                () => {},
                () => {});
        } catch (error) {
            console.error(`Viboard extension D-Bus export failed: ${error}`);
        }
    }

    _handleMethod(method, parameters, invocation) {
        try {
            switch (method) {
            case 'GetState':
                invocation.return_value(GLib.Variant.new(
                    '(s)', [JSON.stringify(this._buildState())]));
                return;
            case 'GetMonitors':
                invocation.return_value(GLib.Variant.new(
                    '(s)', [JSON.stringify(this._monitorList())]));
                return;
            case 'GetActiveMonitor':
                invocation.return_value(GLib.Variant.new(
                    '(s)', [this._getActiveMonitorConnector()]));
                return;
            case 'SetDocked': {
                const [edge, height, connector] = parameters.deepUnpack();
                const result = this._setDocked(edge, height, connector);
                invocation.return_value(
                    GLib.Variant.new('(bs)', [result.ok, result.info]));
                return;
            }
            case 'ClearDocked':
                this._clearPanelState();
                invocation.return_value(GLib.Variant.new(
                    '(bs)', [true, 'docked panel cleared']));
                return;
            case 'SetKeyboardVisible': {
                const [visible] = parameters.deepUnpack();
                this._keyboardVisible = Boolean(visible);
                if (this._panel && this._keyboardVisible) {
                    this._applyPanelWindowGeometry();
                    this._applyKeyboardWindowProperties(
                        this._findKeyboardWindow());
                }
                this._syncPanelStrut();
                this._syncKeyboardOverviewLayer();
                this._syncIndicator();
                invocation.return_value(GLib.Variant.new(
                    '(bs)', [true, `visible=${this._keyboardVisible}`]));
                return;
            }
            case 'SetIndicatorVisible': {
                const [visible] = parameters.deepUnpack();
                this._indicatorEnabled = Boolean(visible);
                this._syncIndicator();
                invocation.return_value(GLib.Variant.new(
                    '(bs)',
                    [true, `indicator=${this._indicatorEnabled}`]));
                return;
            }
            case 'ShowResizeGuide': {
                const [edge, targetHeight, connector] =
                    parameters.deepUnpack();
                const ok = this._showResizeGuide(
                    edge, targetHeight, connector);
                invocation.return_value(GLib.Variant.new(
                    '(bs)', [ok, ok ? 'resize guide shown' : 'no monitor']));
                return;
            }
            case 'HideResizeGuide':
                this._destroyResizeGuide();
                invocation.return_value(GLib.Variant.new(
                    '(bs)', [true, 'resize guide hidden']));
                return;
            default:
                break;
            }
            invocation.return_error_literal(
                Gio.DBusError,
                Gio.DBusError.UNKNOWN_METHOD,
                `Unknown method: ${method}`);
        } catch (error) {
            invocation.return_error_literal(
                Gio.DBusError,
                Gio.DBusError.FAILED,
                error.message);
        }
    }

    _setDocked(edge, height, connector) {
        const side = edge === 'top' ? 'top' : 'bottom';
        let resolvedHeight = 320;
        try {
            resolvedHeight = Math.max(1, Math.round(Number(height)));
        } catch (_e) {
            resolvedHeight = 320;
        }
        const previousWindow = this._panel?.window ?? null;
        this._panel = {
            edge: side,
            height: resolvedHeight,
            connector: typeof connector === 'string' ? connector : '',
            window: previousWindow,
            geometry: null,
        };
        const window = this._findKeyboardWindow();
        if (window)
            this._panel.window = window;
        this._applyPanelWindowGeometry();
        this._syncPanelStrut();
        return {
            ok: true,
            info: `edge=${side} height=${resolvedHeight} ` +
                `connector=${this._panel.connector} ` +
                `window=${Boolean(this._panel.window)}`,
        };
    }
}
