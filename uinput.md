# uinput troubleshooting

viboard now uses `uinput` as its only input backend. This document covers common device and permission issues.

## Missing Python module

If viboard shows a non-dismissible warning bar saying `Key output is disabled: python-uinput is not installed`, the Python module is missing. This can happen when `apt autoremove` removes an orphaned dependency, for example after replacing the old `vboard` package.

Reinstall it and mark it manual so it is not removed again:

```bash
sudo apt install python3-uinput
sudo apt-mark manual python3-uinput
```

Then restart viboard.

If viboard starts with a non-dismissible warning bar such as:

```text
Key output is disabled: Cannot open /dev/uinput ([Errno 19] No such device)
```

or `Key output is disabled: Cannot open /dev/uinput ([Errno 13] Permission denied)`, it usually means the Linux `uinput` kernel module is not loaded, or the current user cannot access `/dev/uinput`. The same reason is printed to the terminal as `Warning: Cannot open /dev/uinput (...)`.

If an unexpected error occurs during backend initialization, the warning bar instead says `Key output is disabled: Could not initialize uinput backend (...)`.

## Fixes

From a source checkout you can also run the setup helper as root to load the
module, install the udev rule for system installs and verify `/dev/uinput`
access:

```bash
sudo bash scripts/setup-uinput.sh
```

Otherwise, follow these steps:

1. Check whether the module is loaded:

```bash
lsmod | grep uinput
```

2. Load it if needed:

```bash
sudo modprobe uinput
```

3. Check that the device exists and inspect its permissions:

```bash
ls -l /dev/uinput
```

4. The Debian package ships `/usr/lib/udev/rules.d/70-viboard-uinput.rules` and `/usr/lib/modules-load.d/viboard-uinput.conf`; its post-install script loads the `uinput` module and reloads/triggers udev automatically. Source/local installs use `scripts/setup-uinput.sh`, which installs the rule to `/etc/udev/rules.d/70-viboard-uinput.rules`. If permissions are still restrictive, reload the rule manually or log out/in:

```bash
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=misc --sysname-match=uinput
```

5. If your distro does not grant access through `uaccess`, add your user to the `input` group and log out/in:

```bash
sudo usermod -a -G input $USER
newgrp input
```

6. To load `uinput` automatically at boot:

```bash
echo 'uinput' | sudo tee /etc/modules-load.d/uinput.conf
```

## Notes

- On some systems, installing the relevant package may also be required, such as `python3-uinput`.
- If the device still cannot be opened after loading the module, verify that your distro exposes `/dev/uinput` and that no udev rule is blocking access.
