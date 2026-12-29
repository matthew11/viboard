project('viboard', version: '0.2.0')

viboard_data_dir = join_paths(get_option('datadir'), 'viboard')
viboard_python_dir = join_paths(viboard_data_dir, 'viboard')
scripts_install_dir = join_paths(viboard_data_dir, 'scripts')
udev_data_dir = join_paths(viboard_data_dir, 'udev')
applications_dir = join_paths(get_option('datadir'), 'applications')
icons_dir = join_paths(get_option('datadir'), 'icons', 'hicolor', 'scalable', 'apps')
metainfo_dir = join_paths(get_option('datadir'), 'metainfo')

install_data(
  'viboard.py',
  install_dir: get_option('bindir'),
  rename: 'viboard',
  install_mode: 'rwxr-xr-x',
)

install_data(
  'uinput.md',
  'LICENSE',
  install_dir: viboard_data_dir,
)

install_data(
  'udev/70-viboard-uinput.rules',
  install_dir: udev_data_dir,
)

install_data(
  files(
    'viboard/__init__.py',
    'viboard/__main__.py',
    'viboard/alternatives.py',
    'viboard/app.py',
    'viboard/appearance.py',
    'viboard/auto_show.py',
    'viboard/backdrop.py',
    'viboard/backdrop_kde.py',
    'viboard/constants.py',
    'viboard/context.py',
    'viboard/dictionaries.py',
    'viboard/dock_resize.py',
    'viboard/desktop.py',
    'viboard/desktop_kde.py',
    'viboard/desktop_gnome.py',
    'viboard/display_server.py',
    'viboard/gesture.py',
    'viboard/gesture_model.py',
    'viboard/hunspell_affix.py',
    'viboard/pre_generation.py',
    'viboard/gnome_bridge.py',
    'viboard/gnome_control.py',
    'viboard/gnome_extension.py',
    'viboard/gtk.py',
    'viboard/header_bar.py',
    'viboard/header_layout.py',
    'viboard/input_backends.py',
    'viboard/keyboard_grid.py',
    'viboard/key_alternatives.py',
    'viboard/keyboard_input.py',
    'viboard/key_templates.py',
    'viboard/keymaps.py',
    'viboard/language_detection.py',
    'viboard/layout_controller.py',
    'viboard/layouts.py',
    'viboard/logging_setup.py',
    'viboard/modifier_options.py',
    'viboard/panel.py',
    'viboard/panel_gnome.py',
    'viboard/panel_layer_shell.py',
    'viboard/panel_x11.py',
    'viboard/panel_mode.py',
    'viboard/plasma_input_panel.py',
    'viboard/plasma_overlay.py',
    'viboard/session.py',
    'viboard/settings.py',
    'viboard/settings_dialog.py',
    'viboard/settings_io.py',
    'viboard/suggestion_bar.py',
    'viboard/theme.py',
    'viboard/theme_library.py',
    'viboard/theme_manager.py',
    'viboard/tray.py',
    'viboard/tray_icon.py',
    'viboard/ui_availability.py',
    'viboard/warning_banner.py',
    'viboard/widgets.py',
    'viboard/window.py',
    'viboard/x11_layout.py',
    'viboard/xkb_layouts.py',
  ),
  install_dir: viboard_python_dir,
)

install_subdir(
  'viboard/gesture_algorithms',
  install_dir: viboard_python_dir,
  exclude_directories: ['__pycache__'],
)

install_subdir(
  'viboard/languages',
  install_dir: viboard_python_dir,
)

install_subdir(
  'viboard/styles',
  install_dir: viboard_python_dir,
  exclude_directories: ['__pycache__'],
)

install_subdir(
  'viboard/renderers',
  install_dir: viboard_python_dir,
  exclude_directories: ['__pycache__'],
)

install_data(
  'viboard/data/system-themes.json',
  install_dir: join_paths(viboard_python_dir, 'data'),
)

gnome_extension_dir = join_paths(
  viboard_data_dir,
  'gnome-extension',
  'viboard@matthew11.github.io',
)
install_data(
  files(
    'gnome-extension/viboard@matthew11.github.io/metadata.json',
    'gnome-extension/viboard@matthew11.github.io/extension.js',
  ),
  install_dir: gnome_extension_dir,
)

install_data(
  'io.github.matthew11.viboard.svg',
  'io.github.matthew11.viboard-symbolic.svg',
  install_dir: icons_dir,
)

foreach size : ['16x16', '24x24', '32x32', '48x48', '64x64', '128x128', '256x256', '512x512']
  install_data(
    join_paths('icons', 'hicolor', size, 'apps', 'io.github.matthew11.viboard.png'),
    install_dir: join_paths(get_option('datadir'), 'icons', 'hicolor', size, 'apps'),
  )
endforeach

install_data(
  'io.github.matthew11.viboard.metainfo.xml',
  install_dir: metainfo_dir,
)

install_data(
  'scripts/uninstall-kwin-rule.sh',
  'scripts/meson-post-install.sh',
  'scripts/setup-uinput.sh',
  install_dir: scripts_install_dir,
  install_mode: 'rwxr-xr-x',
)

desktop_conf = configuration_data()
desktop_conf.set(
  'VIBOARD_EXEC',
  join_paths(get_option('prefix'), get_option('bindir'), 'viboard'),
)
configured_desktop = configure_file(
  input: 'meson/io.github.matthew11.viboard.desktop.in',
  output: 'io.github.matthew11.viboard.desktop',
  configuration: desktop_conf,
)

install_data(configured_desktop, install_dir: applications_dir)

meson.add_install_script(
  'scripts/meson-post-install.sh',
  join_paths(get_option('prefix'), scripts_install_dir),
  get_option('prefix'),
  join_paths(get_option('prefix'), applications_dir),
)

run_target(
  'uninstall-local',
  command: [
    'bash',
    files('scripts/meson-uninstall.sh'),
    get_option('prefix'),
    get_option('bindir'),
    get_option('datadir'),
  ],
)

# Unit tests. They run against the source tree (no install needed) and require
# pytest plus a display for the GUI tests. The "unit-fast" target skips the
# tests that build a real GTK keyboard window.
pytest = find_program('pytest', required: false)
if pytest.found()
  test(
    'unit',
    pytest,
    args: ['-q', join_paths(meson.current_source_dir(), 'tests')],
    workdir: meson.current_source_dir(),
    env: ['PYTHONPATH=' + meson.current_source_dir()],
    timeout: 300,
  )
  test(
    'unit-fast',
    pytest,
    args: [
      '-q',
      '-m',
      'not gui',
      join_paths(meson.current_source_dir(), 'tests'),
    ],
    workdir: meson.current_source_dir(),
    env: ['PYTHONPATH=' + meson.current_source_dir()],
    timeout: 120,
  )
endif
