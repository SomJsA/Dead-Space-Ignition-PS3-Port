package com.hleig.dsignition;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.view.MotionEvent;
import android.view.View;
import java.util.HashMap;
import java.util.Map;

/**
 * Tablet-friendly overlay.  Multiple pointers are tracked independently so a
 * direction can be held while tapping a face button.  Coordinates are based
 * on the current view size, so the same layout works across 16:10 tablets.
 */
final class VirtualPadView extends View {
    private static final int SELECT = 1 << 0, START = 1 << 3;
    private static final int UP = 1 << 4, RIGHT = 1 << 5, DOWN = 1 << 6, LEFT = 1 << 7;
    private static final int L1 = 1 << 10, R1 = 1 << 11;
    private static final int TRIANGLE = 1 << 12, CIRCLE = 1 << 13;
    private static final int CROSS = 1 << 14, SQUARE = 1 << 15;

    private final Paint fill = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint text = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Map<Integer, Integer> pointerButtons = new HashMap<>();
    private int buttons;

    VirtualPadView(Context context) {
        super(context);
        setFocusable(false);
        fill.setStyle(Paint.Style.FILL);
        text.setColor(Color.WHITE);
        text.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
        text.setTextAlign(Paint.Align.CENTER);
        setAlpha(0.92f);
    }

    @Override protected void onDraw(Canvas c) {
        super.onDraw(c);
        final float w = getWidth(), h = getHeight();
        final float r = Math.min(w, h) * 0.065f;
        final float cy = h * 0.72f;
        drawButton(c, w * 0.11f, cy - r * 1.05f, r, "▲", UP);
        drawButton(c, w * 0.11f, cy + r * 1.05f, r, "▼", DOWN);
        drawButton(c, w * 0.065f, cy, r, "◀", LEFT);
        drawButton(c, w * 0.155f, cy, r, "▶", RIGHT);
        drawButton(c, w * 0.87f, cy - r * 1.05f, r, "△", TRIANGLE);
        drawButton(c, w * 0.93f, cy, r, "○", CIRCLE);
        drawButton(c, w * 0.87f, cy + r * 1.05f, r, "×", CROSS);
        drawButton(c, w * 0.81f, cy, r, "□", SQUARE);
        drawButton(c, w * 0.32f, h * 0.14f, r * 0.8f, "SELECT", SELECT);
        drawButton(c, w * 0.68f, h * 0.14f, r * 0.8f, "START", START);
        drawButton(c, w * 0.22f, h * 0.13f, r * 0.75f, "L1", L1);
        drawButton(c, w * 0.78f, h * 0.13f, r * 0.75f, "R1", R1);
    }

    private void drawButton(Canvas c, float x, float y, float r, String label, int mask) {
        fill.setColor((buttons & mask) != 0 ? 0xAA66CCFF : 0x55555566);
        c.drawCircle(x, y, r, fill);
        text.setTextSize(Math.max(16, r * (label.length() > 2 ? 0.34f : 0.72f)));
        c.drawText(label, x, y - (text.ascent() + text.descent()) / 2, text);
    }

    @Override public boolean onTouchEvent(MotionEvent e) {
        final int action = e.getActionMasked();
        if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_POINTER_DOWN ||
            action == MotionEvent.ACTION_MOVE) {
            if (action != MotionEvent.ACTION_MOVE) {
                int i = e.getActionIndex();
                pointerButtons.put(e.getPointerId(i), buttonAt(e.getX(i), e.getY(i)));
            } else {
                for (int i = 0; i < e.getPointerCount(); i++)
                    pointerButtons.put(e.getPointerId(i), buttonAt(e.getX(i), e.getY(i)));
            }
        } else if (action == MotionEvent.ACTION_CANCEL) {
            pointerButtons.clear();
            DeadSpaceIgnitionActivity.nativeResetVirtualPadState();
        } else if (action == MotionEvent.ACTION_UP ||
                   action == MotionEvent.ACTION_POINTER_UP) {
            pointerButtons.remove(e.getPointerId(e.getActionIndex()));
        }
        int next = 0;
        for (int mask : pointerButtons.values()) next |= mask;
        if (next != buttons) {
            buttons = next;
            DeadSpaceIgnitionActivity.nativeSetVirtualPadState(buttons);
            invalidate();
        }
        return true;
    }

    @Override public void onWindowFocusChanged(boolean hasFocus) {
        super.onWindowFocusChanged(hasFocus);
        if (!hasFocus) {
            pointerButtons.clear();
            DeadSpaceIgnitionActivity.nativeResetVirtualPadState();
            if (buttons != 0) {
                buttons = 0;
                DeadSpaceIgnitionActivity.nativeSetVirtualPadState(0);
                invalidate();
            }
        }
    }

    private int buttonAt(float x, float y) {
        final float w = getWidth(), h = getHeight();
        final float r = Math.min(w, h) * 0.065f;
        final float cy = h * 0.72f;
        if (near(x, w * 0.11f, y, cy - r * 1.05f, r * 1.25f)) return UP;
        if (near(x, w * 0.11f, y, cy + r * 1.05f, r * 1.25f)) return DOWN;
        if (near(x, w * 0.065f, y, cy, r * 1.25f)) return LEFT;
        if (near(x, w * 0.155f, y, cy, r * 1.25f)) return RIGHT;
        if (near(x, w * 0.87f, y, cy - r * 1.05f, r * 1.25f)) return TRIANGLE;
        if (near(x, w * 0.93f, y, cy, r * 1.25f)) return CIRCLE;
        if (near(x, w * 0.87f, y, cy + r * 1.05f, r * 1.25f)) return CROSS;
        if (near(x, w * 0.81f, y, cy, r * 1.25f)) return SQUARE;
        if (near(x, w * 0.32f, y, h * 0.14f, r * 1.1f)) return SELECT;
        if (near(x, w * 0.68f, y, h * 0.14f, r * 1.1f)) return START;
        if (near(x, w * 0.22f, y, h * 0.13f, r * 1.05f)) return L1;
        if (near(x, w * 0.78f, y, h * 0.13f, r * 1.05f)) return R1;
        return 0;
    }

    private static boolean near(float x, float cx, float y, float cy, float r) {
        float dx = x - cx, dy = y - cy;
        return dx * dx + dy * dy <= r * r;
    }
}
