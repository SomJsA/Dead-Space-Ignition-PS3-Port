package com.hleig.dsignition;

import android.app.Activity;
import android.graphics.Color;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.File;
import java.io.FileOutputStream;
import java.util.Locale;

/** Measures actual completed game presents, independently of panel refresh. */
final class RuntimeHud extends LinearLayout {
    private final Activity activity;
    private final TextView fps;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private long lastTime, lastFrames;
    private boolean foreground;
    private FileOutputStream samples;

    RuntimeHud(Activity owner) {
        super(owner);
        activity = owner;
        setOrientation(HORIZONTAL);
        setGravity(android.view.Gravity.CENTER_VERTICAL);
        setPadding(12, 0, 6, 0);
        setBackgroundColor(0xB0101B24);
        fps = new TextView(owner);
        fps.setTextColor(0xFF9EE8F0);
        fps.setTextSize(13);
        fps.setText("FPS —");
        fps.setVisibility(owner.getSharedPreferences("launcher", 0).getBoolean("show_fps", true)
                ? VISIBLE : GONE);
        addView(fps);
        Button dump = new Button(owner);
        dump.setText("转储日志");
        dump.setTextSize(12);
        dump.setTextColor(Color.WHITE);
        dump.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xFF245565));
        addView(dump, new LayoutParams(LayoutParams.WRAP_CONTENT,
                Math.round(38 * getResources().getDisplayMetrics().density)));
        dump.setOnClickListener(v -> {
            dump.setEnabled(false);
            new Thread(() -> {
                try {
                    File archive = RuntimeLogs.capture(owner);
                    owner.runOnUiThread(() -> Toast.makeText(owner,
                            "已保存 " + archive.getName() + "\n可在启动器导出", Toast.LENGTH_LONG).show());
                } catch (Exception error) {
                    owner.runOnUiThread(() -> Toast.makeText(owner, "转储失败：" + error.getMessage(), Toast.LENGTH_LONG).show());
                } finally {
                    owner.runOnUiThread(() -> dump.setEnabled(true));
                }
            }, "LogDump").start();
        });
    }

    private final Runnable update = new Runnable() {
        @Override public void run() {
            long now = SystemClock.elapsedRealtime();
            long frames = DeadSpaceIgnitionActivity.nativePresentedFrames();
            if (lastTime != 0 && now > lastTime && frames >= lastFrames) {
                long delta = frames - lastFrames;
                double rate = delta * 1000.0 / (now - lastTime);
                fps.setText(delta > 0
                        ? String.format(Locale.US, "%.1f FPS  ·  %.0f ms  ", rate,
                                (now - lastTime) / (double) delta)
                        : "0.0 FPS  ·  无新画面  ");
                if (samples != null) {
                    try {
                        samples.write(String.format(Locale.US, "%d,%d,%.3f,%d\n", now, frames, rate,
                                foreground ? 1 : 0).getBytes("UTF-8"));
                        samples.flush();
                    } catch (Exception ignored) { }
                }
            }
            lastTime = now;
            lastFrames = frames;
            handler.postDelayed(this, 1000);
        }
    };

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        try {
            samples = new FileOutputStream(new File(RuntimeLogs.directory(activity), "fps.csv"), false);
            samples.write("elapsed_ms,presents,fps,foreground\n".getBytes("UTF-8"));
        } catch (Exception ignored) { }
        handler.post(update);
    }

    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        foreground = hasFocus;
        lastTime = 0; // A new interval after app switching; do not average background time in.
    }

    @Override protected void onDetachedFromWindow() {
        handler.removeCallbacks(update);
        try { if (samples != null) samples.close(); } catch (Exception ignored) { }
        samples = null;
        super.onDetachedFromWindow();
    }
}
