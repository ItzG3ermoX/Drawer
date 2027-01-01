package my.germox.drawer;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.app.DownloadManager;
import android.content.ActivityNotFoundException;
import android.content.ClipData;
import android.content.Context;
import android.content.DialogInterface;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.database.Cursor;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.print.PrintAttributes;
import android.print.PrintManager;
import android.provider.MediaStore;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.DownloadListener;
import android.webkit.JsResult;
import android.webkit.URLUtil;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;
import org.json.JSONObject;

/** Shows the Drawer web page from the person's own server. */
public class MainActivity extends Activity {
    private static final String SETUP = "file:///android_asset/setup.html";
    private static final int PICK = 1, SCAN = 2, ASK_CAMERA = 3;

    private WebView web;
    private ValueCallback<Uri[]> waiting;
    private Intent photoOnly, photoOrFile;                     // waiting for the camera permission
    private String landing;                                    // drop the back history once this page is up

    @Override protected void onCreate(Bundle state) {
        super.onCreate(state);
        web = new WebView(this);
        web.setBackgroundColor(getResources().getColor(R.color.steel));
        setContentView(web, new ViewGroup.LayoutParams(-1, -1));
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setMixedContentMode(WebSettings.MIXED_CONTENT_NEVER_ALLOW);
        s.setUserAgentString(s.getUserAgentString() + " DrawerApp/2");
        web.setWebViewClient(new Pages());
        web.setWebChromeClient(new Chrome());
        web.setDownloadListener(new DownloadListener() {
            @Override public void onDownloadStart(String url, String agent, String disposition, String type, long size) {
                download(url, agent, disposition, type);
            }
        });
        if (state == null || web.restoreState(state) == null) open();
    }

    private String server() {
        return getPreferences(Context.MODE_PRIVATE).getString("server", "");
    }

    private void open() {
        if (server().isEmpty()) setup(false);
        else web.loadUrl(server() + "/");
    }

    private void setup(boolean lost) {
        landing = SETUP;
        // the changing number makes the page load again instead of only moving to a new #part
        web.loadUrl(SETUP + "?" + System.currentTimeMillis() + "#url=" + Uri.encode(server()) + (lost ? "&lost=1" : ""));
    }

    private boolean onSetup() {
        String u = web.getUrl();
        return u != null && u.startsWith(SETUP);
    }

    /** Looks for the server away from the screen's own thread, then opens it. */
    private void find(final String typed) {
        new Thread(new Runnable() {
            @Override public void run() {
                final String base = typed == null ? Finder.scan() : Finder.connect(typed);
                runOnUiThread(new Runnable() {
                    @Override public void run() {
                        if (isFinishing()) return;
                        if (base != null) {
                            getPreferences(Context.MODE_PRIVATE).edit().putString("server", base).apply();
                            landing = base;
                            web.loadUrl(base + "/");
                        } else if (onSetup()) {
                            web.evaluateJavascript(typed == null
                                ? "say('Drawer was not found. Check that it is running and that the phone is on the same Wi-Fi, or type the address.')"
                                : "say('Drawer does not answer at this address. Check the address and that Drawer is running.')", null);
                        }
                    }
                });
            }
        }).start();
    }

    private class Pages extends WebViewClient {
        @Override public boolean shouldOverrideUrlLoading(WebView v, String url) {
            Uri u = Uri.parse(url);
            if ("drawer".equals(u.getScheme())) {
                if ("setup".equals(u.getHost())) setup(false);
                else if ("scan".equals(u.getHost())) startActivityForResult(new Intent(MainActivity.this, ScanActivity.class), SCAN);
                else if ("print".equals(u.getHost())) print();
                else if (onSetup() && "save".equals(u.getHost())) find(u.getQueryParameter("u"));
                else if (onSetup() && "find".equals(u.getHost())) find(null);
                return true;
            }
            Uri home = Uri.parse(server());
            if (home.getHost() != null && home.getHost().equalsIgnoreCase(u.getHost())) return false;
            if ("http".equals(u.getScheme()) || "https".equals(u.getScheme())) {
                try {
                    startActivity(new Intent(Intent.ACTION_VIEW, u));
                } catch (ActivityNotFoundException e) {
                    toast("No browser to open that link.");
                }
            }
            return true;
        }

        @Override public void onReceivedError(WebView v, int code, String text, String url) {
            if (url == null || !url.startsWith("file:")) setup(true);
        }

        @Override public void onPageFinished(WebView v, String url) {
            if (landing != null && url != null && url.startsWith(landing)) {
                landing = null;
                v.clearHistory();
            }
        }
    }

    private class Chrome extends WebChromeClient {
        @Override public boolean onJsConfirm(WebView v, String url, String message, final JsResult result) {
            new AlertDialog.Builder(MainActivity.this).setMessage(message)
                .setPositiveButton(android.R.string.ok, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        result.confirm();
                    }
                })
                .setNegativeButton(android.R.string.cancel, new DialogInterface.OnClickListener() {
                    @Override public void onClick(DialogInterface d, int which) {
                        result.cancel();
                    }
                })
                .setOnCancelListener(new DialogInterface.OnCancelListener() {
                    @Override public void onCancel(DialogInterface d) {
                        result.cancel();
                    }
                }).show();
            return true;
        }

        @Override public boolean onShowFileChooser(WebView v, ValueCallback<Uri[]> cb, FileChooserParams p) {
            if (waiting != null) waiting.onReceiveValue(null);
            waiting = cb;
            boolean photo = false;
            for (String t : p.getAcceptTypes()) photo |= t != null && t.startsWith("image/");

            Intent shot = new Intent(MediaStore.ACTION_IMAGE_CAPTURE);
            shot.putExtra(MediaStore.EXTRA_OUTPUT, ShotProvider.URI);
            shot.setClipData(ClipData.newRawUri("", ShotProvider.URI));
            shot.addFlags(Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_READ_URI_PERMISSION);
            ShotProvider.file(MainActivity.this).delete();

            Intent pick = new Intent(Intent.ACTION_GET_CONTENT).addCategory(Intent.CATEGORY_OPENABLE);
            pick.setType(photo ? "image/*" : "*/*");           // Android does not know .kicad_sch
            pick.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, p.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE);
            Intent both = Intent.createChooser(pick, photo ? "Add a photo" : "Choose files");
            if (photo) both.putExtra(Intent.EXTRA_INITIAL_INTENTS, new Intent[] {shot});
            if (photo && Build.VERSION.SDK_INT >= 23
                    && checkSelfPermission(Manifest.permission.CAMERA) != PackageManager.PERMISSION_GRANTED) {
                photoOnly = p.isCaptureEnabled() ? shot : null;
                photoOrFile = both;
                requestPermissions(new String[] {Manifest.permission.CAMERA}, ASK_CAMERA);
                return true;
            }
            if (photo && p.isCaptureEnabled() && start(shot)) return true;
            if (start(both)) return true;
            waiting = null;
            toast("No app on this phone can choose a file.");
            return false;
        }

    }

    private boolean start(Intent i) {
        try {
            startActivityForResult(i, PICK);
            return true;
        } catch (ActivityNotFoundException e) {
            return false;
        } catch (SecurityException e) {
            return false;
        }
    }

    @Override public void onRequestPermissionsResult(int code, String[] names, int[] results) {
        if (code != ASK_CAMERA || photoOrFile == null) return;
        boolean yes = results.length > 0 && results[0] == PackageManager.PERMISSION_GRANTED;
        if (!yes) photoOrFile.removeExtra(Intent.EXTRA_INITIAL_INTENTS);     // a photo from the gallery still works
        boolean ok = yes && photoOnly != null && start(photoOnly) || start(photoOrFile);
        photoOnly = photoOrFile = null;
        if (!ok && waiting != null) {
            waiting.onReceiveValue(null);
            waiting = null;
        }
    }

    private void print() {
        PrintManager pm = (PrintManager) getSystemService(PRINT_SERVICE);
        if (pm == null) {
            toast("This phone cannot print. Open the page on a computer.");
            return;
        }
        pm.print("Drawer labels", web.createPrintDocumentAdapter("Drawer labels"),
            new PrintAttributes.Builder().setMediaSize(PrintAttributes.MediaSize.ISO_A4).build());
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        if (request == SCAN) {
            if (result == RESULT_OK && data != null) {
                web.evaluateJavascript("onScan(" + JSONObject.quote(data.getStringExtra("text")) + ")", null);
            }
            return;
        }
        if (request != PICK || waiting == null) return;
        Uri[] got = null;
        if (result == RESULT_OK) {
            if (data != null && data.getClipData() != null && data.getClipData().getItemCount() > 0) {
                ClipData c = data.getClipData();
                got = new Uri[c.getItemCount()];
                for (int i = 0; i < got.length; i++) got[i] = c.getItemAt(i).getUri();
            } else if (data != null && data.getData() != null) {
                got = new Uri[] {data.getData()};
            }
            if (ShotProvider.file(this).length() > 0) got = new Uri[] {ShotProvider.URI};
        }
        waiting.onReceiveValue(got);
        waiting = null;
    }

    private void download(String url, String agent, String disposition, String type) {
        try {
            String name = URLUtil.guessFileName(url, disposition, type);
            DownloadManager.Request r = new DownloadManager.Request(Uri.parse(url));
            r.addRequestHeader("User-Agent", agent);
            String cookie = CookieManager.getInstance().getCookie(url);
            if (cookie != null) r.addRequestHeader("Cookie", cookie);
            r.setTitle(name);
            r.setNotificationVisibility(DownloadManager.Request.VISIBILITY_VISIBLE_NOTIFY_COMPLETED);
            if (Build.VERSION.SDK_INT >= 29) r.setDestinationInExternalPublicDir(Environment.DIRECTORY_DOWNLOADS, name);
            else r.setDestinationInExternalFilesDir(this, Environment.DIRECTORY_DOWNLOADS, name);
            long id = ((DownloadManager) getSystemService(DOWNLOAD_SERVICE)).enqueue(r);
            boolean pdf = name.toLowerCase(java.util.Locale.ROOT).endsWith(".pdf");
            toast((pdf ? "Opening " : "Downloading ") + name);
            if (pdf) openWhenDone(id, 120);
        } catch (RuntimeException e) {
            toast("The download did not start.");
        }
    }

    /** A WebView cannot show a PDF, so it goes to the phone's PDF app once it has arrived. */
    private void openWhenDone(final long id, final int tries) {
        new Handler().postDelayed(new Runnable() {
            @Override public void run() {
                DownloadManager dm = (DownloadManager) getSystemService(DOWNLOAD_SERVICE);
                Cursor c = dm.query(new DownloadManager.Query().setFilterById(id));
                int status = 0;
                if (c != null) {
                    if (c.moveToFirst()) status = c.getInt(c.getColumnIndex(DownloadManager.COLUMN_STATUS));
                    c.close();
                }
                if (status == DownloadManager.STATUS_SUCCESSFUL) {
                    Uri file = dm.getUriForDownloadedFile(id);
                    if (file == null || isFinishing()) return;
                    try {
                        startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(file, "application/pdf")
                            .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION));
                    } catch (RuntimeException e) {
                        toast("The PDF is in your downloads. Install a PDF app to open it.");
                    }
                } else if (status == DownloadManager.STATUS_FAILED) {
                    toast("The datasheet did not download. Try again.");
                } else if (status != 0 && tries > 0) {
                    openWhenDone(id, tries - 1);
                }
            }
        }, 500);
    }

    private void toast(String text) {
        Toast.makeText(this, text, Toast.LENGTH_LONG).show();
    }

    @Override public void onBackPressed() {
        web.evaluateJavascript("(function(){var d=document.getElementById('dlg');if(d&&d.open){d.close();return 1}return 0})()",
            new ValueCallback<String>() {
                @Override public void onReceiveValue(String closed) {
                    if ("1".equals(closed)) return;
                    if (web.canGoBack()) web.goBack();
                    else finish();
                }
            });
    }

    @Override protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        web.saveState(out);
    }

    @Override protected void onPause() {
        super.onPause();
        web.onPause();
        CookieManager.getInstance().flush();
    }

    @Override protected void onResume() {
        super.onResume();
        web.onResume();
    }

    @Override protected void onDestroy() {
        ((ViewGroup) web.getParent()).removeView(web);
        web.destroy();
        super.onDestroy();
    }
}
