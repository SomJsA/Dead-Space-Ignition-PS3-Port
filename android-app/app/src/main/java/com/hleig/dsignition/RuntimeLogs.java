package com.hleig.dsignition;

import android.content.Context;
import android.os.Build;
import android.os.Process;
import java.io.*;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.concurrent.TimeUnit;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;

/** Own-process diagnostics; exported only when the player requests it. */
final class RuntimeLogs {
    private static final String[] SAVE_FILES = {"ICON0.PNG", "PARAM.PFD", "PARAM.SFO", "PROFILE.DAT"};
    private static final String[] SAVE_KEYS = {"trace", "system", "hardware"};
    static File elf(Context c) {
        return new File(c.getFilesDir(), "NPUB30269/PS3_GAME/USRDIR/EBOOT.elf");
    }

    static File directory(Context c) {
        File dir = new File(c.getFilesDir(), "logs");
        if (!dir.isDirectory() && !dir.mkdirs()) throw new IllegalStateException("无法创建日志目录");
        return dir;
    }

    private static File saveDirectory(Context c) {
        return new File(c.getFilesDir(), "NPUB30269/gamedata/dev_hdd0/home/00000001/savedata/NPUB30269-SAVEDATA");
    }

    private static void copy(InputStream input, OutputStream output) throws IOException {
        byte[] buffer = new byte[32768]; int n;
        while ((n = input.read(buffer)) != -1) output.write(buffer, 0, n);
    }

    static synchronized void stageAssetSave(Context c, String key) throws IOException {
        boolean valid = false;
        for (String item : SAVE_KEYS) if (item.equals(key)) valid = true;
        if (!valid) throw new IOException("未知测试存档");
        File save = saveDirectory(c);
        if (!save.isDirectory() && !save.mkdirs()) throw new IOException("无法创建存档目录");
        File backup = new File(directory(c), "launcher-save-backup");
        if (!backup.isDirectory()) {
            if (!backup.mkdirs()) throw new IOException("无法创建存档备份");
            for (String name : SAVE_FILES) {
                File source = new File(save, name);
                if (source.isFile()) try (InputStream in = new FileInputStream(source);
                                          OutputStream out = new FileOutputStream(new File(backup, name))) { copy(in, out); }
            }
        }
        String root = "test-saves/" + key + "/";
        for (String name : SAVE_FILES) {
            File target = new File(save, name);
            File temporary = new File(save, name + ".launcher-new");
            try (InputStream in = c.getAssets().open(root + name);
                 OutputStream out = new FileOutputStream(temporary)) { copy(in, out); }
            if (target.exists() && !target.delete()) throw new IOException("无法替换存档 " + name);
            if (!temporary.renameTo(target)) throw new IOException("无法发布存档 " + name);
        }
    }

    static synchronized boolean hasLauncherBackup(Context c) {
        File backup = new File(directory(c), "launcher-save-backup");
        return new File(backup, "PROFILE.DAT").isFile();
    }

    static synchronized void restoreLauncherSave(Context c) throws IOException {
        File backup = new File(directory(c), "launcher-save-backup");
        if (!hasLauncherBackup(c)) throw new IOException("没有可恢复的启动前存档");
        File save = saveDirectory(c);
        if (!save.isDirectory() && !save.mkdirs()) throw new IOException("无法创建存档目录");
        for (String name : SAVE_FILES) {
            File source = new File(backup, name);
            if (!source.isFile()) continue;
            try (InputStream in = new FileInputStream(source);
                 OutputStream out = new FileOutputStream(new File(save, name))) { copy(in, out); }
        }
    }

    static synchronized File capture(Context c) throws Exception {
        File dir = directory(c);
        String stamp = new SimpleDateFormat("yyyyMMdd-HHmmss-SSS", Locale.US).format(new Date());
        File destination = new File(dir, "Ignition-" + stamp + ".zip");
        File temporary = new File(dir, destination.getName() + ".tmp");
        File logcat = new File(dir, "logcat.tmp");
        java.lang.Process process = new ProcessBuilder("logcat", "-d", "-v", "threadtime",
                "--uid=" + Process.myUid(), "-t", "3000")
                .redirectErrorStream(true).redirectOutput(logcat).start();
        if (!process.waitFor(5, TimeUnit.SECONDS)) {
            process.destroyForcibly();
            throw new IOException("logcat 读取超时，请重试");
        }
        try (ZipOutputStream zip = new ZipOutputStream(new FileOutputStream(temporary))) {
            String version = c.getPackageManager().getPackageInfo(c.getPackageName(), 0).versionName;
            zip.putNextEntry(new ZipEntry("device.txt"));
            String info = "Dead Space Ignition Android " + version + "\n" +
                    "device=" + Build.MANUFACTURER + " " + Build.MODEL + "\n" +
                    "android=" + Build.VERSION.RELEASE + " api=" + Build.VERSION.SDK_INT + "\n" +
                    "abi=" + String.join(",", Build.SUPPORTED_ABIS) + "\n" +
                    "created=" + stamp + "\n" +
                    "FPS counts completed guest presents over wall time; it is not display refresh rate.\n" +
                    "Each log is limited to its last 16 MiB. Missing logs are omitted.\n";
            zip.write(info.getBytes("UTF-8"));
            zip.closeEntry();
            add(zip, new File(elf(c).getPath() + ".runtime.log"), "runtime.log");
            add(zip, new File(dir, "fps.csv"), "fps.csv");
            add(zip, logcat, "logcat.txt");
        } catch (Exception error) {
            temporary.delete();
            throw error;
        } finally {
            logcat.delete();
        }
        if (!temporary.renameTo(destination)) throw new IOException("日志包保存失败");
        c.getSharedPreferences("launcher", 0).edit().putString("last_log", destination.getPath()).apply();
        return destination;
    }

    private static void add(ZipOutputStream zip, File file, String name) throws IOException {
        if (!file.isFile()) return;
        zip.putNextEntry(new ZipEntry(name));
        try (RandomAccessFile input = new RandomAccessFile(file, "r")) {
            long remaining = Math.min(input.length(), 16L * 1024 * 1024);
            input.seek(input.length() - remaining);
            byte[] buffer = new byte[32768];
            while (remaining > 0) {
                int n = input.read(buffer, 0, (int) Math.min(buffer.length, remaining));
                if (n < 0) break;
                zip.write(buffer, 0, n);
                remaining -= n;
            }
        }
        zip.closeEntry();
    }
}
