package com.hleig.dsignition;

import android.app.Activity;
import android.content.Intent;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.os.Bundle;
import android.widget.*;
import java.io.*;

public final class LauncherActivity extends Activity {
    private static final int EXPORT_LOG = 40;
    private TextView status;
    private Button export;
    private File archive;

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        if (state != null && state.getString("archive") != null) archive = new File(state.getString("archive"));
        ScrollView scroll = new ScrollView(this);
        scroll.setFillViewport(true);
        scroll.setBackground(new GradientDrawable(GradientDrawable.Orientation.TL_BR,
                new int[]{0xFF07131C, 0xFF142C36, 0xFF071018}));
        LinearLayout body = new LinearLayout(this);
        body.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(26);
        body.setPadding(pad, pad, pad, pad);
        scroll.addView(body);
        setContentView(scroll);
        TextView eyebrow = label("ANDROID  /  ARM64", 12, 0xFF7BCBD5);
        body.addView(eyebrow);
        TextView title = label("DEAD SPACE  IGNITION", 28, Color.WHITE);
        title.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        body.addView(title);
        body.addView(label("触摸控制 · Vulkan · 本地游戏数据", 14, 0xFFB0C3CC));
        status = label("", 14, 0xFFB0C3CC);
        LinearLayout.LayoutParams statusLayout = new LinearLayout.LayoutParams(-1, -2);
        statusLayout.setMargins(0, dp(16), 0, dp(10));
        body.addView(status, statusLayout);

        CheckBox showFps = new CheckBox(this);
        showFps.setButtonTintList(android.content.res.ColorStateList.valueOf(0xFF7BCBD5));
        showFps.setText("游戏中显示帧率与平均帧耗时");
        showFps.setTextColor(Color.WHITE);
        showFps.setChecked(getSharedPreferences("launcher", 0).getBoolean("show_fps", true));
        showFps.setOnCheckedChangeListener((button, checked) ->
                getSharedPreferences("launcher", 0).edit().putBoolean("show_fps", checked).apply());
        body.addView(showFps);
        CheckBox profile = new CheckBox(this);
        profile.setButtonTintList(android.content.res.ColorStateList.valueOf(0xFF7BCBD5));
        profile.setText("记录性能采样（排查卡顿，下次启动生效）");
        profile.setTextColor(Color.WHITE);
        profile.setChecked(getSharedPreferences("launcher", 0).getBoolean("profile_native", false));
        profile.setOnCheckedChangeListener((button, checked) ->
                getSharedPreferences("launcher", 0).edit().putBoolean("profile_native", checked).apply());
        body.addView(profile);
        body.addView(label("测试入口（会先备份当前存档）", 12, 0xFF9AB0BB));
        String[] profileKeys = {"normal", "trace", "system", "hardware"};
        Spinner testProfile = new Spinner(this);
        ArrayAdapter<String> profileAdapter = new ArrayAdapter<String>(this,
                android.R.layout.simple_spinner_item,
                new String[]{"正常存档 / 主线进度", "Trace Route / hack_1_4", "System Override / hack_2b_1", "Hardware Crack / hack_1_5"});
        profileAdapter.setDropDownViewResource(android.R.layout.simple_spinner_dropdown_item);
        testProfile.setAdapter(profileAdapter);
        body.addView(testProfile, new LinearLayout.LayoutParams(-1, dp(48)));
        Button start = button("启动游戏", body);
        start.setOnClickListener(v -> {
            if (!RuntimeLogs.elf(this).isFile()) {
                new android.app.AlertDialog.Builder(this).setTitle("缺少游戏数据")
                    .setMessage("请将原工程的游戏数据放到：\n" + RuntimeLogs.elf(this).getParent())
                    .setPositiveButton("确定", null).show();
                return;
            }
            start.setEnabled(false);
            String key = profileKeys[testProfile.getSelectedItemPosition()];
            new Thread(() -> {
                try {
                    if (!"normal".equals(key)) RuntimeLogs.stageAssetSave(this, key);
                    runOnUiThread(() -> {
                        start.setEnabled(true);
                        startActivity(new Intent(this, DeadSpaceIgnitionActivity.class));
                    });
                } catch (Exception error) {
                    runOnUiThread(() -> { start.setEnabled(true); showError(error); });
                }
            }, "StageSave").start();
        });
        export = button("转储并导出日志", body);
        export.setOnClickListener(v -> createExport());
        Button restore = button("恢复启动前存档", body);
        restore.setEnabled(RuntimeLogs.hasLauncherBackup(this));
        restore.setOnClickListener(v -> new Thread(() -> {
            try {
                RuntimeLogs.restoreLauncherSave(this);
                runOnUiThread(() -> Toast.makeText(this, "已恢复启动前存档", Toast.LENGTH_LONG).show());
            } catch (Exception error) { runOnUiThread(() -> showError(error)); }
        }, "RestoreSave").start());
        body.addView(label("日志包包含运行日志、FPS 采样、应用 logcat 和设备信息。\n" +
                "游戏内也可随时点击“转储日志”；日志保存在本机。", 12, 0xFF9AB0BB));
        refresh();
    }

    private void refresh() {
        status.setText((RuntimeLogs.elf(this).isFile() ? "游戏数据已就绪" : "尚未找到游戏数据") +
                "  ·  " + android.os.Build.MODEL + "  ·  Android " + android.os.Build.VERSION.RELEASE);
    }

    @Override protected void onResume() { super.onResume(); if (status != null) refresh(); }
    private int dp(int value) { return Math.round(value * getResources().getDisplayMetrics().density); }
    private TextView label(String text, int size, int color) {
        TextView view = new TextView(this); view.setText(text); view.setTextSize(size);
        view.setTextColor(color); view.setPadding(0, dp(3), 0, dp(3)); return view;
    }
    private Button button(String text, LinearLayout body) {
        Button view = new Button(this); view.setText(text); view.setAllCaps(false);
        view.setBackgroundTintList(android.content.res.ColorStateList.valueOf(0xFF245565));
        view.setTextColor(Color.WHITE);
        LinearLayout.LayoutParams layout = new LinearLayout.LayoutParams(dp(290), dp(48));
        layout.setMargins(0, dp(7), 0, dp(7)); body.addView(view, layout); return view;
    }

    private void createExport() {
        export.setEnabled(false);
        new Thread(() -> {
            try {
                archive = RuntimeLogs.capture(this);
                runOnUiThread(() -> {
                    Intent document = new Intent(Intent.ACTION_CREATE_DOCUMENT);
                    document.addCategory(Intent.CATEGORY_OPENABLE);
                    document.setType("application/zip");
                    document.putExtra(Intent.EXTRA_TITLE, archive.getName());
                    try { startActivityForResult(document, EXPORT_LOG); }
                    catch (Exception error) { export.setEnabled(true); showError(error); }
                });
            } catch (Exception error) { runOnUiThread(() -> { export.setEnabled(true); showError(error); }); }
        }, "LogExport").start();
    }

    private void showError(Exception error) {
        Toast.makeText(this, "日志导出失败：" + error.getMessage(), Toast.LENGTH_LONG).show();
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        if (archive != null) state.putString("archive", archive.getPath());
        super.onSaveInstanceState(state);
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request != EXPORT_LOG) return;
        export.setEnabled(true);
        if (result != RESULT_OK || data == null || data.getData() == null || archive == null) return;
        final File selected = archive;
        final android.net.Uri uri = data.getData();
        new Thread(() -> {
            try (InputStream input = new FileInputStream(selected);
                 OutputStream output = getContentResolver().openOutputStream(uri)) {
                if (output == null) throw new IOException("无法写入所选位置");
                byte[] buffer = new byte[32768]; int n;
                while ((n = input.read(buffer)) != -1) output.write(buffer, 0, n);
                runOnUiThread(() -> Toast.makeText(this, "日志已导出", Toast.LENGTH_LONG).show());
            } catch (Exception error) { runOnUiThread(() -> showError(error)); }
        }, "LogSave").start();
    }
}
