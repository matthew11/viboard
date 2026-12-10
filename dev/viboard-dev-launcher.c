#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdlib.h>
#include <wchar.h>

#ifndef VIBOARD_SOURCE
#define VIBOARD_SOURCE "viboard.py"
#endif

#ifndef VIBOARD_DEV_APP_ID
#define VIBOARD_DEV_APP_ID "io.github.matthew11.viboard.dev"
#endif

int main(int argc, char **argv)
{
    /* GTK must connect to the normal session display, but the
     * zwp_input_panel_v1 global is only exposed on KWin's input-method
     * connection.  Preserve that socket for the input-panel visibility
     * proxy before hiding it from GTK. */
    const char *wayland_socket = getenv("WAYLAND_SOCKET");
    if (wayland_socket != NULL && wayland_socket[0] != '\0') {
        setenv("VIBOARD_IM_SOCKET_FD", wayland_socket, 1);
    }
    unsetenv("WAYLAND_SOCKET");
    setenv("VIBOARD_APP_ID", VIBOARD_DEV_APP_ID, 1);

    const char *source = getenv("VIBOARD_DEV_SOURCE");
    if (source == NULL) {
        source = VIBOARD_SOURCE;
    }

    int py_argc = argc + 1;
    wchar_t **py_argv = calloc((size_t)(py_argc + 1), sizeof(wchar_t *));
    if (py_argv == NULL) {
        return 1;
    }

    py_argv[0] = Py_DecodeLocale(argv[0], NULL);
    py_argv[1] = Py_DecodeLocale(source, NULL);
    for (int i = 1; i < argc; ++i) {
        py_argv[i + 1] = Py_DecodeLocale(argv[i], NULL);
    }
    py_argv[py_argc] = NULL;

    return Py_Main(py_argc, py_argv);
}
