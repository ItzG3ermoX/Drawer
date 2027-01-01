package my.germox.drawer;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.hardware.Camera;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.HandlerThread;
import android.view.Gravity;
import android.view.Surface;
import android.view.SurfaceHolder;
import android.view.SurfaceView;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;

/** Live QR scanner. Returns the text of the first code it sees. */
@SuppressWarnings("deprecation")                           // the old camera API works on every Android version
public class ScanActivity extends Activity implements SurfaceHolder.Callback, Camera.PreviewCallback {
    private static final int ASK = 7;

    private SurfaceView view;
    private TextView note;
    private Camera camera;
    private boolean ready, done, light;
    private int width, height, turn;
    private HandlerThread thread;
    private Handler worker;
    private final Handler main = new Handler();

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.BLACK);
        view = new SurfaceView(this);
        root.addView(view, new FrameLayout.LayoutParams(-1, -1, Gravity.CENTER));
        root.addView(new Frame(), new FrameLayout.LayoutParams(-1, -1));
        int pad = (int) (16 * getResources().getDisplayMetrics().density);
        note = new TextView(this);
        note.setText("Point the camera at a label");
        note.setTextColor(Color.WHITE);
        note.setTextSize(18);
        note.setGravity(Gravity.CENTER);
        note.setPadding(pad, pad * 2, pad, pad);
        root.addView(note, new FrameLayout.LayoutParams(-1, -2, Gravity.TOP));
        LinearLayout bar = new LinearLayout(this);
        bar.setGravity(Gravity.CENTER);
        bar.setPadding(pad, pad, pad, pad);
        Button lamp = new Button(this);
        lamp.setText("Light");
        lamp.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                lamp();
            }
        });
        Button cancel = new Button(this);
        cancel.setText("Cancel");
        cancel.setOnClickListener(new View.OnClickListener() {
            @Override public void onClick(View v) {
                finish();
            }
        });
        bar.addView(lamp);
        bar.addView(cancel);
        root.addView(bar, new FrameLayout.LayoutParams(-1, -2, Gravity.BOTTOM));
        setContentView(root);
        view.getHolder().addCallback(this);
        if (Build.VERSION.SDK_INT >= 23 && !allowed()) requestPermissions(new String[] {Manifest.permission.CAMERA}, ASK);
    }

    private boolean allowed() {
        return Build.VERSION.SDK_INT < 23 || checkSelfPermission(Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED;
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (code != ASK) return;
        if (allowed()) start();
        else note.setText("Drawer may not use the camera. Allow it in Android settings under Apps, Drawer, Permissions.");
    }

    @Override protected void onResume() {
        super.onResume();
        start();
    }

    @Override protected void onPause() {
        stop();
        super.onPause();
    }

    @Override public void surfaceCreated(SurfaceHolder h) {
        ready = true;
        start();
    }

    @Override public void surfaceChanged(SurfaceHolder h, int format, int w, int hh) {}

    @Override public void surfaceDestroyed(SurfaceHolder h) {
        ready = false;
        stop();
    }

    private void start() {
        if (camera != null || !ready || done || !allowed()) return;
        try {
            int id = 0;
            Camera.CameraInfo info = new Camera.CameraInfo();
            for (int i = 0; i < Camera.getNumberOfCameras(); i++) {
                Camera.getCameraInfo(i, info);
                if (info.facing == Camera.CameraInfo.CAMERA_FACING_BACK) {
                    id = i;
                    break;
                }
            }
            Camera.getCameraInfo(id, info);
            camera = Camera.open(id);
            Camera.Parameters p = camera.getParameters();
            Camera.Size best = null;
            for (Camera.Size s : p.getSupportedPreviewSizes()) {
                if (best == null || Math.abs(s.width * s.height - 1280 * 720) < Math.abs(best.width * best.height - 1280 * 720)) best = s;
            }
            width = best.width;
            height = best.height;
            p.setPreviewSize(width, height);
            List<String> focus = p.getSupportedFocusModes();
            if (focus != null && focus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE)) {
                p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_PICTURE);
            } else if (focus != null && focus.contains(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO)) {
                p.setFocusMode(Camera.Parameters.FOCUS_MODE_CONTINUOUS_VIDEO);
            }
            camera.setParameters(p);
            int[] angles = {0, 90, 180, 270};
            int screen = angles[getWindowManager().getDefaultDisplay().getRotation() & 3];
            turn = info.facing == Camera.CameraInfo.CAMERA_FACING_FRONT
                ? (360 - (info.orientation + screen) % 360) % 360 : (info.orientation - screen + 360) % 360;
            camera.setDisplayOrientation(turn);
            fit();
            camera.setPreviewDisplay(view.getHolder());
            thread = new HandlerThread("scan");
            thread.start();
            worker = new Handler(thread.getLooper());
            camera.startPreview();
            camera.setOneShotPreviewCallback(this);
        } catch (Exception e) {
            stop();
            note.setText("The camera did not start. Close other camera apps and try again.");
        }
    }

    /** Keeps the picture's shape: the view may be larger than the screen, never stretched. */
    private void fit() {
        View root = (View) view.getParent();
        float w = turn % 180 == 0 ? width : height, h = turn % 180 == 0 ? height : width;
        if (root.getWidth() == 0) return;
        float k = Math.max(root.getWidth() / w, root.getHeight() / h);
        view.setLayoutParams(new FrameLayout.LayoutParams(Math.round(w * k), Math.round(h * k), Gravity.CENTER));
    }

    private void stop() {
        light = false;
        if (camera != null) {
            camera.setOneShotPreviewCallback(null);
            camera.stopPreview();
            camera.release();
            camera = null;
        }
        if (thread != null) {
            thread.quit();
            thread = null;
            worker = null;
        }
    }

    private void lamp() {
        if (camera == null) return;
        try {
            Camera.Parameters p = camera.getParameters();
            light = !light;
            p.setFlashMode(light ? Camera.Parameters.FLASH_MODE_TORCH : Camera.Parameters.FLASH_MODE_OFF);
            camera.setParameters(p);
        } catch (RuntimeException e) {
            light = false;                                 // this phone has no light
        }
    }

    @Override public void onPreviewFrame(final byte[] data, final Camera from) {
        if (worker == null || data == null) return;
        final int w = width, h = height;
        worker.post(new Runnable() {
            @Override public void run() {
                final String text = Codes.read(data, w, h);
                main.post(new Runnable() {
                    @Override public void run() {
                        if (done || camera == null || camera != from) return;
                        if (text == null) {
                            camera.setOneShotPreviewCallback(ScanActivity.this);
                            return;
                        }
                        done = true;
                        setResult(RESULT_OK, new Intent().putExtra("text", text));
                        finish();
                    }
                });
            }
        });
    }

    /** The square that shows where to hold the label. */
    private class Frame extends View {
        private final Paint line = new Paint();

        Frame() {
            super(ScanActivity.this);
            line.setStyle(Paint.Style.STROKE);
            line.setColor(0xFFF2B544);
            line.setStrokeWidth(4 * getResources().getDisplayMetrics().density);
        }

        @Override protected void onDraw(Canvas c) {
            float s = Math.min(getWidth(), getHeight()) * 0.62f, x = (getWidth() - s) / 2, y = (getHeight() - s) / 2;
            c.drawRect(x, y, x + s, y + s, line);
        }
    }
}
