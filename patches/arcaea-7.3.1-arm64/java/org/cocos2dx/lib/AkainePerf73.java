package org.cocos2dx.lib;

import android.content.Context;
import android.os.Build;
import android.view.Display;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.WindowManager;

public final class AkainePerf73 {
    private static boolean loaded;
    private static float lastRate;

    public static void prepare() {
        try {
            lastRate = 0.0f;
            if (!loaded) {
                System.loadLibrary("akaine_perf73");
                loaded = true;
            }
            prepareNative();
        } catch (LinkageError | RuntimeException ignored) {
        }
    }

    private static float resolvePeakRefreshRate(Cocos2dxGLSurfaceView view) {
        float peak = 120.0f;
        try {
            Display display = view.getDisplay();
            if (display == null) {
                Context ctx = view.getContext();
                if (ctx != null) {
                    Object svc = ctx.getSystemService(Context.WINDOW_SERVICE);
                    if (svc instanceof WindowManager) {
                        display = ((WindowManager) svc).getDefaultDisplay();
                    }
                }
            }
            if (display != null) {
                Display.Mode[] modes = display.getSupportedModes();
                if (modes != null) {
                    for (int i = 0; i < modes.length; i++) {
                        Display.Mode m = modes[i];
                        if (m != null) {
                            float r = m.getRefreshRate();
                            if (r > peak && r <= 240.0f) {
                                peak = r;
                            }
                        }
                    }
                }
            }
        } catch (Throwable ignored) {
        }
        return peak;
    }

    public static void applyFrameRate(long intervalNs) {
        try {
            if (Build.VERSION.SDK_INT >= 30) {
                Cocos2dxGLSurfaceView view = Cocos2dxGLSurfaceView.getInstance();
                if (view == null) {
                    return;
                }
                float target = (intervalNs == 16666668L) ? 60.0f : resolvePeakRefreshRate(view);
                if (lastRate != target) {
                    SurfaceHolder holder = view.getHolder();
                    if (holder != null) {
                        Surface surface = holder.getSurface();
                        if (surface != null) {
                            surface.setFrameRate(target, Surface.FRAME_RATE_COMPATIBILITY_FIXED_SOURCE);
                            lastRate = target;
                        }
                    }
                }
            }
        } catch (Throwable ignored) {
        }
    }

    public static native long paceCap60(long nextTargetNs);

    private static native boolean prepareNative();
}
