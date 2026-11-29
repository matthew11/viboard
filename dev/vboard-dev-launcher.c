#define PY_SSIZE_T_CLEAN
#include <Python.h>
#include <stdlib.h>
#include <wchar.h>

#ifndef VBOARD_SOURCE
#define VBOARD_SOURCE "vboard.py"
#endif

int main(int argc, char **argv)
{
    unsetenv("WAYLAND_SOCKET");

    const char *source = getenv("VBOARD_DEV_SOURCE");
    if (source == NULL) {
        source = VBOARD_SOURCE;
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
