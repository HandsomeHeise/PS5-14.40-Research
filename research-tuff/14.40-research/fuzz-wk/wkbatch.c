// wkbatch.c — load a list of pages through WebKitGTK in one process.
//
// MiniBrowser costs ~2.5 s of startup per page; this pays it once and then streams
// pages through a single WebView. Prints "PAGE <n> <path>" and flushes before every
// load, so if the process dies the last PAGE line names the input that killed it.
//
// A mutant can wedge the WebProcess (JS loop). The first version of this harness
// tore the view down and rebuilt it in-process, which deletes the page and its VM
// while JS is still executing and produces teardown use-after-frees that no normal
// page load can reach. So a timeout now aborts: print "RESUME <argv index>" and
// _exit(3) without any GTK teardown. The caller restarts the batch at that index.
//
// exit codes: 0 all pages loaded, 2 usage/display, 3 timeout
//
// build: ./build_wkbatch.sh
// usage: ./wkbatch <timeout_ms> page1.html page2.html ...

#include <gtk/gtk.h>
#include <webkit/webkit.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static int g_timeoutMs = 4000;
static FILE* g_out;
static int g_iterTimedOut = 0;
static GMainLoop* g_loop;
static GtkWindow* g_win;
static guint g_timerId = 0;

static gboolean on_timeout(gpointer data)
{
    (void)data;
    g_timerId = 0;
    g_iterTimedOut = 1;
    if (g_loop)
        g_main_loop_quit(g_loop);
    return G_SOURCE_REMOVE;
}

static void on_load_changed(WebKitWebView* view, WebKitLoadEvent ev, gpointer data)
{
    (void)view; (void)data;
    if (ev == WEBKIT_LOAD_FINISHED) {
        if (g_loop)
            g_main_loop_quit(g_loop);
    }
}

int main(int argc, char** argv)
{
    if (argc < 3) {
        fprintf(stderr, "usage: %s <timeout_ms> <page>...\n", argv[0]);
        return 2;
    }
    g_timeoutMs = atoi(argv[1]);
    g_out = stdout;

    if (!gtk_init_check()) {
        fprintf(stderr, "wkbatch: cannot open display\n");
        return 2;
    }

    g_win = GTK_WINDOW(gtk_window_new());
    gtk_window_set_default_size(g_win, 900, 700);
    WebKitWebView* view = WEBKIT_WEB_VIEW(webkit_web_view_new());
    g_signal_connect(view, "load-changed", G_CALLBACK(on_load_changed), NULL);
    gtk_window_set_child(g_win, GTK_WIDGET(view));
    gtk_widget_set_visible(GTK_WIDGET(view), TRUE);
    gtk_window_present(g_win);
    g_loop = g_main_loop_new(NULL, FALSE);

    int loaded = 0;
    for (int i = 2; i < argc; i++) {
        g_iterTimedOut = 0;

        char* uri = g_filename_to_uri(argv[i], NULL, NULL);
        if (!uri) {
            fprintf(stderr, "wkbatch: bad path %s\n", argv[i]);
            continue;
        }

        fprintf(g_out, "PAGE %d %s\n", i - 1, argv[i]);
        fflush(g_out);

        g_timerId = g_timeout_add((guint)g_timeoutMs, on_timeout, NULL);
        webkit_web_view_load_uri(view, uri);
        g_main_loop_run(g_loop);
        if (g_timerId) {
            g_source_remove(g_timerId);
            g_timerId = 0;
        }
        g_free(uri);

        if (g_iterTimedOut) {
            fprintf(g_out, "TIMEOUT %d %s\n", i - 1, argv[i]);
            // "DONE n": n pages of this process's list were consumed, the last one by
            // timeout. The caller resumes at its own index base + n.
            fprintf(g_out, "DONE %d\n", i - 1);
            fflush(g_out);
            _exit(3);
        }

        loaded++;
        fprintf(g_out, "OK %d %s\n", i - 1, argv[i]);
        fflush(g_out);
    }

    fprintf(g_out, "SUMMARY loaded=%d\n", loaded);
    fflush(g_out);
    return 0;
}
