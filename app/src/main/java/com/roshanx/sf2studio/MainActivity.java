package com.roshanx.sf2studio;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.graphics.Color;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.Environment;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Base64;
import android.view.Gravity;
import android.view.View;
import android.view.Window;
import android.webkit.DownloadListener;
import android.webkit.JavascriptInterface;
import android.webkit.JsPromptResult;
import android.webkit.JsResult;
import android.webkit.ValueCallback;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Button;
import android.widget.EditText;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.TextView;
import android.widget.Toast;
import android.app.AlertDialog;

import com.chaquo.python.PyObject;
import com.chaquo.python.Python;
import com.chaquo.python.android.AndroidPlatform;

import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.net.HttpURLConnection;
import java.net.URL;

public class MainActivity extends Activity {
    private static final int REQ_FILE_CHOOSER = 1001;
    private static final int REQ_STORAGE_PERM = 1002;
    private static final int REQ_TERMUX_PERM = 1003;
    private static final String PERM_TERMUX = "com.termux.permission.RUN_COMMAND";
    private String pendingTermuxCmd = null;

    private WebView webView;
    private LinearLayout splashView;
    private TextView statusText;
    private TextView subText;
    private ProgressBar progressBar;
    private Button retryBtn;
    private Button permBtn;

    private ValueCallback<Uri[]> filePathCallback;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private int activePort = 0;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        buildUI();
        if (hasStoragePermission()) {
            startEmbeddedStudio();
        } else {
            showStoragePrompt();
        }
    }

    private void buildUI() {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(Color.parseColor("#0b1120"));

        webView = new WebView(this);
        webView.setVisibility(View.GONE);
        webView.setBackgroundColor(Color.parseColor("#0b1120"));
        configureWebView();
        root.addView(webView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        splashView = new LinearLayout(this);
        splashView.setOrientation(LinearLayout.VERTICAL);
        splashView.setGravity(Gravity.CENTER);
        splashView.setPadding(64, 64, 64, 64);
        splashView.setBackgroundColor(Color.parseColor("#0b1120"));

        ImageView logoView = new ImageView(this);
        logoView.setImageResource(R.mipmap.ic_launcher);
        LinearLayout.LayoutParams logoLp = new LinearLayout.LayoutParams(240, 240);
        logoLp.bottomMargin = 26;
        splashView.addView(logoView, logoLp);

        TextView title = new TextView(this);
        title.setText("SF2 BUNDLE STUDIO PRO");
        title.setTextColor(Color.parseColor("#f8fafc"));
        title.setTextSize(22f);
        title.setTypeface(null, Typeface.BOLD);
        title.setGravity(Gravity.CENTER);
        splashView.addView(title);

        TextView badge = new TextView(this);
        badge.setText("v4.3  •  Universal TexDec • FSB5 Vorbis & SOUNDS_JUNE");
        badge.setTextColor(Color.parseColor("#38bdf8"));
        badge.setTextSize(12.5f);
        badge.setGravity(Gravity.CENTER);
        badge.setPadding(0, 8, 0, 26);
        splashView.addView(badge);

        progressBar = new ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal);
        progressBar.setIndeterminate(true);
        progressBar.getIndeterminateDrawable().setColorFilter(
                Color.parseColor("#06b6d4"), android.graphics.PorterDuff.Mode.SRC_IN);
        LinearLayout.LayoutParams pbLp = new LinearLayout.LayoutParams(440, 14);
        splashView.addView(progressBar, pbLp);

        statusText = new TextView(this);
        statusText.setText("Starting Bundle Engine...");
        statusText.setTextColor(Color.parseColor("#34d399"));
        statusText.setTextSize(13.5f);
        statusText.setGravity(Gravity.CENTER);
        statusText.setPadding(0, 20, 0, 6);
        splashView.addView(statusText);

        subText = new TextView(this);
        subText.setText("UnityPy + Native TexDec + Hybrid Termux Bridge load ho raha hai...");
        subText.setTextColor(Color.parseColor("#94a3b8"));
        subText.setTextSize(11.5f);
        subText.setGravity(Gravity.CENTER);
        splashView.addView(subText);

        permBtn = new Button(this);
        permBtn.setText("Allow All Files Access (/sdcard/SF2)");
        permBtn.setBackgroundColor(Color.parseColor("#0ea5e9"));
        permBtn.setTextColor(Color.parseColor("#0b1120"));
        permBtn.setVisibility(View.GONE);
        LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        btnLp.topMargin = 20;
        permBtn.setOnClickListener(v -> requestStoragePermission());
        splashView.addView(permBtn, btnLp);

        retryBtn = new Button(this);
        retryBtn.setText("Retry Launch");
        retryBtn.setBackgroundColor(Color.parseColor("#38bdf8"));
        retryBtn.setTextColor(Color.parseColor("#0b1120"));
        retryBtn.setVisibility(View.GONE);
        LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        rLp.topMargin = 14;
        retryBtn.setOnClickListener(v -> startEmbeddedStudio());
        splashView.addView(retryBtn, rLp);

        root.addView(splashView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        setContentView(root);
    }

    private boolean hasStoragePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return Environment.isExternalStorageManager();
        }
        return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
    }

    private void showStoragePrompt() {
        progressBar.setVisibility(View.GONE);
        permBtn.setVisibility(View.VISIBLE);
        statusText.setText("Storage Permission Zaroori Hai");
        subText.setText("/sdcard/SF2 folder se bundles aur models read/save karne ke liye permission allow karein.");
        requestStoragePermission();
    }

    private void requestStoragePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            try {
                Intent intent = new Intent(Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION);
                intent.setData(Uri.parse("package:" + getPackageName()));
                startActivityForResult(intent, REQ_STORAGE_PERM);
            } catch (Exception e) {
                Intent intent = new Intent(Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION);
                startActivityForResult(intent, REQ_STORAGE_PERM);
            }
        } else {
            requestPermissions(new String[]{
                    Manifest.permission.READ_EXTERNAL_STORAGE,
                    Manifest.permission.WRITE_EXTERNAL_STORAGE
            }, REQ_STORAGE_PERM);
        }
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (activePort > 0) {
            ensureTermuxHelperRunningAsync();
        }
        if (activePort == 0 && hasStoragePermission() && permBtn.getVisibility() == View.VISIBLE) {
            permBtn.setVisibility(View.GONE);
            startEmbeddedStudio();
        }
    }

    private void startEmbeddedStudio() {
        progressBar.setVisibility(View.VISIBLE);
        retryBtn.setVisibility(View.GONE);
        permBtn.setVisibility(View.GONE);
        statusText.setText("Starting embedded Python engine...");
        subText.setText("Bundle Editor v3.2 + 3D Model Editor v15 load ho raha hai...");

        new Thread(() -> {
            try {
                if (!Python.isStarted()) {
                    Python.start(new AndroidPlatform(MainActivity.this));
                }
                PyObject entry = Python.getInstance().getModule("android_entry");
                entry.callAttr("set_native_lib_dir", getApplicationInfo().nativeLibraryDir);
                int port = entry.callAttr("start_server", 8080).toInt();
                activePort = port;
                ensureTermuxHelperRunningAsync();
                final String url = "http://127.0.0.1:" + port + "/";
                uiHandler.post(() -> {
                    webView.setVisibility(View.VISIBLE);
                    webView.loadUrl(url);
                });
            } catch (final Throwable t) {
                t.printStackTrace();
                uiHandler.post(() -> {
                    progressBar.setVisibility(View.GONE);
                    retryBtn.setVisibility(View.VISIBLE);
                    statusText.setText("Startup Error");
                    subText.setText(String.valueOf(t.getMessage()));
                });
            }
        }).start();
    }

    private void configureWebView() {
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setAllowFileAccess(true);
        ws.setAllowContentAccess(true);
        ws.setUseWideViewPort(true);
        ws.setLoadWithOverviewMode(true);
        ws.setSupportZoom(true);
        ws.setBuiltInZoomControls(true);
        ws.setDisplayZoomControls(false);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.addJavascriptInterface(new BlobDownloadBridge(), "AndroidDL");
        webView.addJavascriptInterface(new TermuxBridge(), "AndroidTermux");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView view, String url) {
                if (url != null && url.startsWith("http://127.0.0.1")) {
                    view.loadUrl(url);
                    return true;
                }
                return false;
            }

            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (splashView != null && splashView.getVisibility() == View.VISIBLE) {
                    splashView.animate()
                            .alpha(0f)
                            .setDuration(260)
                            .withEndAction(() -> splashView.setVisibility(View.GONE))
                            .start();
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView view, ValueCallback<Uri[]> callback, FileChooserParams params) {
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = callback;
                Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                intent.addCategory(Intent.CATEGORY_OPENABLE);
                intent.setType("*/*");
                if (params != null && params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) {
                    intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                }
                try {
                    startActivityForResult(Intent.createChooser(intent, "Select File"), REQ_FILE_CHOOSER);
                } catch (Exception e) {
                    filePathCallback = null;
                    return false;
                }
                return true;
            }

            @Override
            public boolean onJsAlert(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton("OK", (d, w) -> result.confirm())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, final JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton("Yes", (d, w) -> result.confirm())
                        .setNegativeButton("No", (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView view, String url, String message, String defaultValue, final JsPromptResult result) {
                final EditText input = new EditText(MainActivity.this);
                input.setText(defaultValue);
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setView(input)
                        .setPositiveButton("OK", (d, w) -> result.confirm(input.getText().toString()))
                        .setNegativeButton("Cancel", (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }
        });

        webView.setDownloadListener(new DownloadListener() {
            @Override
            public void onDownloadStart(String url, String ua, String cd, String mime, long len) {
                String fname = "sf2_download.bin";
                if (cd != null && cd.contains("filename=")) {
                    fname = cd.substring(cd.indexOf("filename=") + 9).replace("\"", "").trim();
                } else if (url != null && url.contains("/")) {
                    String last = url.substring(url.lastIndexOf('/') + 1).split("\\?")[0];
                    if (!last.isEmpty()) fname = last;
                }
                final String finalName = fname;
                if (url != null && url.startsWith("blob:")) {
                    String js = "(async()=>{try{const r=await fetch('" + url + "');const b=await r.blob();const fr=new FileReader();"
                            + "fr.onloadend=()=>AndroidDL.saveBase64('" + finalName.replace("'", "") + "', fr.result.split(',')[1]||'');"
                            + "fr.readAsDataURL(b);}catch(e){}})();";
                    webView.evaluateJavascript(js, null);
                } else if (url != null && url.startsWith("http")) {
                    new Thread(() -> downloadHttpToSf2(url, finalName)).start();
                }
            }
        });
    }

    private File getOutputDir() {
        File sf2 = new File(Environment.getExternalStorageDirectory(), "SF2");
        if (!sf2.exists()) sf2.mkdirs();
        if (sf2.exists() && sf2.canWrite()) return sf2;
        return Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS);
    }

    private void downloadHttpToSf2(String urlStr, String fileName) {
        try {
            HttpURLConnection conn = (HttpURLConnection) new URL(urlStr).openConnection();
            File out = new File(getOutputDir(), fileName);
            try (InputStream is = conn.getInputStream(); FileOutputStream fos = new FileOutputStream(out)) {
                byte[] buf = new byte[16384];
                int n;
                while ((n = is.read(buf)) > 0) fos.write(buf, 0, n);
            }
            uiHandler.post(() -> Toast.makeText(MainActivity.this, "Saved: " + out.getAbsolutePath(), Toast.LENGTH_LONG).show());
        } catch (Exception e) {
            uiHandler.post(() -> Toast.makeText(MainActivity.this, "Download error: " + e.getMessage(), Toast.LENGTH_LONG).show());
        }
    }

    private class BlobDownloadBridge {
        @JavascriptInterface
        public void saveBase64(String fileName, String b64) {
            try {
                byte[] data = Base64.decode(b64, Base64.DEFAULT);
                File out = new File(getOutputDir(), fileName);
                try (FileOutputStream fos = new FileOutputStream(out)) {
                    fos.write(data);
                }
                uiHandler.post(() -> Toast.makeText(MainActivity.this, "Saved: " + out.getAbsolutePath(), Toast.LENGTH_LONG).show());
            } catch (Exception e) {
                uiHandler.post(() -> Toast.makeText(MainActivity.this, "Save error: " + e.getMessage(), Toast.LENGTH_LONG).show());
            }
        }
    }


    private void ensureTermuxHelperRunningAsync() {
        if (!hasTermuxPermission()) return;
        new Thread(() -> {
            try {
                HttpURLConnection c = (HttpURLConnection) new URL("http://127.0.0.1:8090/bridge/ping").openConnection();
                c.setConnectTimeout(500);
                c.setReadTimeout(500);
                int code = c.getResponseCode();
                c.disconnect();
                if (code == 200) return;
            } catch (Throwable ignored) {}
            String cmd = "nohup python /sdcard/SF2/.sf2_bundle_studio/sf2_termux_helper.py >/dev/null 2>&1 &";
            launchTermuxCommand(cmd, true);
        }).start();
    }

    private boolean isTermuxInstalled() {
        try {
            getPackageManager().getPackageInfo("com.termux", 0);
            return true;
        } catch (Throwable e) {
            return false;
        }
    }

    private boolean hasTermuxPermission() {
        if (!isTermuxInstalled()) return false;
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
            return checkSelfPermission(PERM_TERMUX) == PackageManager.PERMISSION_GRANTED;
        }
        return true;
    }

    private boolean launchTermuxCommand(String shellCmd, boolean background) {
        try {
            Intent intent = new Intent();
            intent.setClassName("com.termux", "com.termux.app.RunCommandService");
            intent.setAction("com.termux.RUN_COMMAND");
            intent.putExtra("com.termux.RUN_COMMAND_PATH", "/data/data/com.termux/files/usr/bin/bash");
            if (background) {
                intent.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{"-lc", shellCmd});
                intent.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
            } else {
                intent.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{"-lc", shellCmd + "; echo ''; echo '--- Done! You can switch back to SF2 Bundle Studio ---'; read"});
                intent.putExtra("com.termux.RUN_COMMAND_BACKGROUND", false);
                intent.putExtra("com.termux.RUN_COMMAND_SESSION_ACTION", "0");
            }
            intent.putExtra("com.termux.RUN_COMMAND_WORKDIR", "/data/data/com.termux/files/home");
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                startForegroundService(intent);
            } else {
                startService(intent);
            }
            return true;
        } catch (Throwable e) {
            return false;
        }
    }

    private class TermuxBridge {
        @JavascriptInterface
        public boolean isTermuxInstalledJs() {
            return isTermuxInstalled();
        }

        @JavascriptInterface
        public boolean hasPermission() {
            return hasTermuxPermission();
        }

        @JavascriptInterface
        public void copyText(String txt) {
            uiHandler.post(() -> {
                try {
                    ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                    if (cm != null) {
                        cm.setPrimaryClip(ClipData.newPlainText("SF2 Command", txt));
                        Toast.makeText(MainActivity.this, "Command copied to clipboard!", Toast.LENGTH_SHORT).show();
                    }
                } catch (Throwable ignored) {}
            });
        }

        @JavascriptInterface
        public boolean autoStartHelper() {
            if (!hasTermuxPermission()) return false;
            String cmd = "nohup python /sdcard/SF2/.sf2_bundle_studio/sf2_termux_helper.py >/dev/null 2>&1 &";
            return launchTermuxCommand(cmd, true);
        }

        @JavascriptInterface
        public String runCommand(String shellCmd) {
            if (!isTermuxInstalled()) {
                copyText(shellCmd);
                return "NO_TERMUX";
            }
            if (!hasTermuxPermission()) {
                pendingTermuxCmd = shellCmd;
                uiHandler.post(() -> {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                        requestPermissions(new String[]{PERM_TERMUX}, REQ_TERMUX_PERM);
                    }
                });
                return "PERM_REQUESTED";
            }
            boolean ok = launchTermuxCommand(shellCmd, false);
            if (!ok) {
                copyText(shellCmd);
                return "BLOCKED";
            }
            return "OK";
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_TERMUX_PERM) {
            boolean granted = grantResults != null && grantResults.length > 0 && grantResults[0] == PackageManager.PERMISSION_GRANTED;
            if (granted) {
                if (pendingTermuxCmd != null) {
                    String cmd = pendingTermuxCmd;
                    pendingTermuxCmd = null;
                    if (!launchTermuxCommand(cmd, false)) {
                        new TermuxBridge().copyText(cmd);
                    }
                }
                uiHandler.post(() -> {
                    if (webView != null) {
                        webView.evaluateJavascript("window.onTermuxPermResult && window.onTermuxPermResult(true);", null);
                    }
                });
            } else {
                if (pendingTermuxCmd != null) {
                    new TermuxBridge().copyText(pendingTermuxCmd);
                    pendingTermuxCmd = null;
                }
            }
        }
    }

    @Override
    protected void onActivityResult(int reqCode, int resCode, Intent data) {
        super.onActivityResult(reqCode, resCode, data);
        if (reqCode == REQ_FILE_CHOOSER) {
            if (filePathCallback == null) return;
            Uri[] results = null;
            if (resCode == Activity.RESULT_OK && data != null) {
                if (data.getClipData() != null) {
                    int cnt = data.getClipData().getItemCount();
                    results = new Uri[cnt];
                    for (int i = 0; i < cnt; i++) results[i] = data.getClipData().getItemAt(i).getUri();
                } else if (data.getData() != null) {
                    results = new Uri[]{data.getData()};
                }
            }
            filePathCallback.onReceiveValue(results);
            filePathCallback = null;
        } else if (reqCode == REQ_STORAGE_PERM) {
            if (hasStoragePermission()) {
                startEmbeddedStudio();
            } else {
                Toast.makeText(this, "Storage permission needed for /sdcard/SF2", Toast.LENGTH_LONG).show();
            }
        }
    }

    @Override
    public void onBackPressed() {
        if (webView != null && webView.getVisibility() == View.VISIBLE && webView.canGoBack()) {
            webView.goBack();
        } else {
            super.onBackPressed();
        }
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        new Thread(() -> {
            try {
                if (Python.isStarted()) {
                    Python.getInstance().getModule("android_entry").callAttr("stop_server");
                }
                try {
                    HttpURLConnection c = (HttpURLConnection) new URL("http://127.0.0.1:8090/bridge/shutdown").openConnection();
                    c.setConnectTimeout(400);
                    c.setReadTimeout(400);
                    c.getResponseCode();
                    c.disconnect();
                } catch (Throwable ignored) {}
            } catch (Throwable ignored) {}
        }).start();
    }
}
