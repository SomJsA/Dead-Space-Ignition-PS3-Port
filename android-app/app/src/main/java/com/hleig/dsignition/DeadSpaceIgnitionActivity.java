package com.hleig.dsignition;

import android.os.Bundle;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.view.Gravity;
import android.widget.FrameLayout;
import org.libsdl.app.SDLActivity;

/** SDLActivity plus a touch-only PS3 pad overlay for tablet play. */
public final class DeadSpaceIgnitionActivity extends SDLActivity {
    public static native void nativeSetVirtualPadState(int buttons);
    public static native void nativeResetVirtualPadState();
    public static native long nativePresentedFrames();

    @Override
    protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        addContentView(new VirtualPadView(this),
                new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                                           ViewGroup.LayoutParams.MATCH_PARENT));
        FrameLayout.LayoutParams stats = new FrameLayout.LayoutParams(
                ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT,
                Gravity.TOP | Gravity.CENTER_HORIZONTAL);
        stats.topMargin = (int) (8 * getResources().getDisplayMetrics().density);
        addContentView(new RuntimeHud(this), stats);
    }

    @Override
    protected String[] getArguments() {
        // The launch script places a PS3_GAME tree in the app-private files
        // directory.  ADB can stage it through run-as without broad storage
        // permissions, and the native runner derives its VFS root from this
        // exact EBOOT path.
        String elf = getFilesDir().getAbsolutePath() + "/NPUB30269/PS3_GAME/USRDIR/EBOOT.elf";
        return getSharedPreferences("launcher", 0).getBoolean("profile_native", false)
                ? new String[] { elf, "--profile-native" } : new String[] { elf };
    }
}
