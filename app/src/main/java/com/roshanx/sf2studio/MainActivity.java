package com.roshanx.sf2studio;

import android.Manifest;
import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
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
    private static final String ENGINE_VERSION = "5.4.0";
    private static final int SERVER_PORT = 8085;
    private static final String SERVER_URL = "http://127.0.0.1:" + SERVER_PORT + "/";
    private static final String PING_URL = "http://127.0.0.1:" + SERVER_PORT + "/api/ping";
    private static final String SHUTDOWN_URL = "http://127.0.0.1:" + SERVER_PORT + "/api/shutdown";
    private static final String SERVER_DIR_NAME = ".sf2_bundle_v5";

    private WebView webView;
    private LinearLayout splashView;
    private TextView statusText;
    private TextView subText;
    private ProgressBar progressBar;
    private Button permBtn;
    private Button retryBtn;
    private Button copyFixBtn;

    private ValueCallback<Uri[]> filePathCallback;
    private final Handler uiHandler = new Handler(Looper.getMainLooper());
    private volatile boolean serverReady = false;
    private volatile boolean launching = false;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        requestWindowFeature(Window.FEATURE_NO_TITLE);
        buildUI();
        checkPermissionsAndLaunch();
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
        badge.setText("v5.4  •  Auto-Termux Native Engine (Full Speed)");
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
        statusText.setText("Starting Native Termux Engine...");
        statusText.setTextColor(Color.parseColor("#34d399"));
        statusText.setTextSize(14f);
        statusText.setGravity(Gravity.CENTER);
        statusText.setPadding(0, 20, 0, 6);
        splashView.addView(statusText);

        subText = new TextView(this);
        subText.setText("UnityPy + ASTC + FFmpeg + Universal TexDec auto-connect ho raha hai...");
        subText.setTextColor(Color.parseColor("#94a3b8"));
        subText.setTextSize(12f);
        subText.setGravity(Gravity.CENTER);
        splashView.addView(subText);

        permBtn = new Button(this);
        permBtn.setText("Grant Required Permission");
        permBtn.setBackgroundColor(Color.parseColor("#0ea5e9"));
        permBtn.setTextColor(Color.parseColor("#0b1120"));
        permBtn.setVisibility(View.GONE);
        LinearLayout.LayoutParams btnLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        btnLp.topMargin = 20;
        permBtn.setOnClickListener(v -> checkPermissionsAndLaunch());
        splashView.addView(permBtn, btnLp);

        retryBtn = new Button(this);
        retryBtn.setText("Retry Auto-Start");
        retryBtn.setBackgroundColor(Color.parseColor("#10b981"));
        retryBtn.setTextColor(Color.parseColor("#0b1120"));
        retryBtn.setVisibility(View.GONE);
        LinearLayout.LayoutParams rLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        rLp.topMargin = 18;
        retryBtn.setOnClickListener(v -> startAutoTermuxServer());
        splashView.addView(retryBtn, rLp);

        copyFixBtn = new Button(this);
        copyFixBtn.setText("Copy 1-Line Termux Start Command");
        copyFixBtn.setBackgroundColor(Color.parseColor("#f59e0b"));
        copyFixBtn.setTextColor(Color.parseColor("#0b1120"));
        copyFixBtn.setVisibility(View.GONE);
        LinearLayout.LayoutParams cLp = new LinearLayout.LayoutParams(
                LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        cLp.topMargin = 12;
        copyFixBtn.setOnClickListener(v -> {
            String cmd = getOneLineBootstrapCmd();
            copyTextToClipboard(cmd);
            Toast.makeText(this, "Command copied! Termux kholkar paste karein.", Toast.LENGTH_LONG).show();
        });
        splashView.addView(copyFixBtn, cLp);

        root.addView(splashView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        setContentView(root);
    }

    private File getServerDir() {
        File sf2 = new File(Environment.getExternalStorageDirectory(), "SF2");
        File dir = new File(sf2, SERVER_DIR_NAME);
        if (!dir.exists()) dir.mkdirs();
        return dir;
    }

    private String getOneLineBootstrapCmd() {
        String srvPath = new File(getServerDir(), "bundle_studio_pro.py").getAbsolutePath();
        return "mkdir -p ~/.termux && (grep -q '^allow-external-apps *= *true' ~/.termux/termux.properties 2>/dev/null "
                + "|| echo 'allow-external-apps=true' >> ~/.termux/termux.properties) && "
                + "termux-reload-settings 2>/dev/null || true; python " + srvPath;
    }

    private boolean hasStoragePermission() {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            return Environment.isExternalStorageManager();
        }
        return checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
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

    private void checkPermissionsAndLaunch() {
        if (!hasStoragePermission()) {
            progressBar.setVisibility(View.GONE);
            permBtn.setVisibility(View.VISIBLE);
            permBtn.setText("Allow All Files Access (/sdcard/SF2)");
            statusText.setText("Storage Permission Zaroori Hai");
            subText.setText("/sdcard/SF2 mein bundles aur server sync karne ke liye permission allow karein.");
            requestStoragePermission();
            return;
        }
        if (!isTermuxInstalled()) {
            progressBar.setVisibility(View.GONE);
            retryBtn.setVisibility(View.VISIBLE);
            statusText.setText("Termux Installed Nahi Mila");
            subText.setText("Please Termux install karein aur Retry Auto-Start dabayein.");
            return;
        }
        if (!hasTermuxPermission()) {
            progressBar.setVisibility(View.GONE);
            permBtn.setVisibility(View.VISIBLE);
            permBtn.setText("Allow Termux Auto-Start");
            statusText.setText("Termux Auto-Start Permission Allow Karein");
            subText.setText("Ek baar Allow karne ke baad Termux har baar background mein auto-start hoga.");
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.M) {
                requestPermissions(new String[]{PERM_TERMUX}, REQ_TERMUX_PERM);
            }
            return;
        }
        startAutoTermuxServer();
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

    private void extractServerAssets() throws Exception {
        File dstDir = getServerDir();
        String[] assetFiles = getAssets().list("sf2_bundle_server");
        if (assetFiles == null || assetFiles.length == 0) return;

        // Check if version matches and all files already exist
        File verFile = new File(dstDir, "version.txt");
        boolean needExtract = !verFile.exists();
        if (!needExtract) {
            try {
                byte[] b = new byte[(int) Math.min(verFile.length(), 64)];
                try (InputStream is = new java.io.FileInputStream(verFile)) {
                    int n = is.read(b);
                    String cur = n > 0 ? new String(b, 0, n, "UTF-8").trim() : "";
                    if (!ENGINE_VERSION.equals(cur)) needExtract = true;
                }
            } catch (Exception e) {
                needExtract = true;
            }
        }
        for (String fn : assetFiles) {
            if (!new File(dstDir, fn).exists()) {
                needExtract = true;
                break;
            }
        }
        if (!needExtract) return;

        for (String fn : assetFiles) {
            File out = new File(dstDir, fn);
            try (InputStream is = getAssets().open("sf2_bundle_server/" + fn);
                 FileOutputStream fos = new FileOutputStream(out)) {
                byte[] buf = new byte[16384];
                int n;
                while ((n = is.read(buf)) > 0) fos.write(buf, 0, n);
            }
        }
    }

    private String pingServerVersion() {
        try {
            HttpURLConnection c = (HttpURLConnection) new URL(PING_URL).openConnection();
            c.setConnectTimeout(450);
            c.setReadTimeout(450);
            int code = c.getResponseCode();
            if (code == 200) {
                byte[] buf = new byte[512];
                int n = c.getInputStream().read(buf);
                c.disconnect();
                return n > 0 ? new String(buf, 0, n, "UTF-8") : "ok";
            }
            c.disconnect();
        } catch (Throwable ignored) {}
        return null;
    }

    private boolean launchTermuxBackground(String shellCmd) {
        try {
            Intent intent = new Intent();
            intent.setClassName("com.termux", "com.termux.app.RunCommandService");
            intent.setAction("com.termux.RUN_COMMAND");
            intent.putExtra("com.termux.RUN_COMMAND_PATH", "/data/data/com.termux/files/usr/bin/bash");
            intent.putExtra("com.termux.RUN_COMMAND_ARGUMENTS", new String[]{"-lc", shellCmd});
            intent.putExtra("com.termux.RUN_COMMAND_WORKDIR", "/data/data/com.termux/files/home");
            intent.putExtra("com.termux.RUN_COMMAND_BACKGROUND", true);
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

    private void startAutoTermuxServer() {
        if (launching) return;
        launching = true;
        uiHandler.post(() -> {
            progressBar.setVisibility(View.VISIBLE);
            permBtn.setVisibility(View.GONE);
            retryBtn.setVisibility(View.GONE);
            copyFixBtn.setVisibility(View.GONE);
            statusText.setText("Syncing & Starting Native Termux Engine...");
            subText.setText("1-2 second mein studio automatically khul jayega...");
        });

        new Thread(() -> {
            try {
                extractServerAssets();
                String srvPath = new File(getServerDir(), "bundle_studio_pro.py").getAbsolutePath();
                String logPath = new File(getServerDir(), "server.log").getAbsolutePath();

                String pong = pingServerVersion();
                if (pong != null && !pong.contains(ENGINE_VERSION)) {
                    // Restart outdated server version cleanly
                    try {
                        HttpURLConnection c = (HttpURLConnection) new URL(SHUTDOWN_URL).openConnection();
                        c.setConnectTimeout(400);
                        c.getResponseCode();
                        c.disconnect();
                        Thread.sleep(450);
                    } catch (Throwable ignored) {}
                    pong = null;
                }

                if (pong == null) {
                    String cmd = "nohup python " + srvPath + " >" + logPath + " 2>&1 &";
                    launchTermuxBackground(cmd);
                    for (int i = 0; i < 36; i++) {
                        Thread.sleep(300);
                        pong = pingServerVersion();
                        if (pong != null) break;
                    }
                }

                if (pong != null) {
                    serverReady = true;
                    uiHandler.post(() -> {
                        webView.setVisibility(View.VISIBLE);
                        webView.loadUrl(SERVER_URL);
                    });
                } else {
                    uiHandler.post(() -> {
                        progressBar.setVisibility(View.GONE);
                        retryBtn.setVisibility(View.VISIBLE);
                        copyFixBtn.setVisibility(View.VISIBLE);
                        statusText.setText("Termux Background Launch Ready Nahi Hua");
                        subText.setText("Agar pehli baar chala rahe hain to 'Copy 1-Line Termux Start Command' dabakar ek baar Termux mein paste karein, phir Retry dabayein.");
                    });
                }
            } catch (final Throwable t) {
                uiHandler.post(() -> {
                    progressBar.setVisibility(View.GONE);
                    retryBtn.setVisibility(View.VISIBLE);
                    copyFixBtn.setVisibility(View.VISIBLE);
                    statusText.setText("Startup Error");
                    subText.setText(String.valueOf(t.getMessage()));
                });
            } finally {
                launching = false;
            }
        }).start();
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (!serverReady && !launching && hasStoragePermission() && hasTermuxPermission()) {
            startAutoTermuxServer();
        } else if (serverReady && hasTermuxPermission()) {
            // Silently keep native server alive if Android paused Termux while in background
            new Thread(() -> {
                if (pingServerVersion() == null) {
                    String srvPath = new File(getServerDir(), "bundle_studio_pro.py").getAbsolutePath();
                    String logPath = new File(getServerDir(), "server.log").getAbsolutePath();
                    launchTermuxBackground("nohup python " + srvPath + " >" + logPath + " 2>&1 &");
                }
            }).start();
        }
    }

    private void configureWebView() {
        WebSettings ws = webView.getSettings();
        ws.setJavaScriptEnabled(true);
        ws.setDomStorageEnabled(true);
        ws.setMediaPlaybackRequiresUserGesture(false);
        ws.setAllowFileAccess(true);
        ws.setAllowContentAccess(true);
        ws.setUseWideViewPort(true);
        ws.setLoadWithOverviewMode(true);
        ws.setBuiltInZoomControls(true);
        ws.setDisplayZoomControls(false);
        ws.setSupportZoom(true);
        ws.setMixedContentMode(WebSettings.MIXED_CONTENT_ALWAYS_ALLOW);

        webView.addJavascriptInterface(new BlobDownloadBridge(), "AndroidDL");
        webView.addJavascriptInterface(new TermuxClipboardBridge(), "AndroidTermux");

        webView.setWebViewClient(new WebViewClient() {
            @Override
            public void onPageFinished(WebView view, String url) {
                super.onPageFinished(view, url);
                if (splashView.getVisibility() == View.VISIBLE) {
                    splashView.animate().alpha(0f).setDuration(200).withEndAction(() -> splashView.setVisibility(View.GONE)).start();
                }
            }
        });

        webView.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onShowFileChooser(WebView wv, ValueCallback<Uri[]> cb, FileChooserParams params) {
                if (filePathCallback != null) filePathCallback.onReceiveValue(null);
                filePathCallback = cb;
                try {
                    Intent intent = new Intent(Intent.ACTION_GET_CONTENT);
                    intent.addCategory(Intent.CATEGORY_OPENABLE);
                    intent.setType("*/*");
                    if (params.getMode() == FileChooserParams.MODE_OPEN_MULTIPLE) {
                        intent.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
                    }
                    startActivityForResult(Intent.createChooser(intent, "Select File"), REQ_FILE_CHOOSER);
                    return true;
                } catch (Exception e) {
                    filePathCallback = null;
                    return false;
                }
            }

            @Override
            public boolean onJsAlert(WebView view, String url, String message, JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton("OK", (d, w) -> result.confirm())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsConfirm(WebView view, String url, String message, JsResult result) {
                new AlertDialog.Builder(MainActivity.this)
                        .setMessage(message)
                        .setPositiveButton("OK", (d, w) -> result.confirm())
                        .setNegativeButton("Cancel", (d, w) -> result.cancel())
                        .setOnCancelListener(d -> result.cancel())
                        .show();
                return true;
            }

            @Override
            public boolean onJsPrompt(WebView view, String url, String message, String defaultValue, JsPromptResult result) {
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
                String fname = "";
                if (cd != null && cd.contains("filename=")) {
                    fname = cd.substring(cd.indexOf("filename=") + 9).split(";")[0].replace("\"", "").trim();
                }
                if (fname.isEmpty() && url != null && url.contains("name=")) {
                    try {
                        Uri u = Uri.parse(url);
                        String qn = u.getQueryParameter("name");
                        if (qn != null && !qn.trim().isEmpty()) fname = qn.trim();
                    } catch (Throwable ignored) {}
                }
                if (fname.isEmpty() && url != null && url.contains("/")) {
                    String last = url.substring(url.lastIndexOf('/') + 1).split("\\?")[0];
                    if (!last.isEmpty()) fname = last;
                }
                if (fname.isEmpty()) fname = "sf2_download.bin";
                if ("image/png".equalsIgnoreCase(mime) && !fname.toLowerCase().endsWith(".png")) {
                    fname = fname + ".png";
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
            try {
                android.media.MediaScannerConnection.scanFile(MainActivity.this, new String[]{out.getAbsolutePath()}, null, null);
            } catch (Throwable ignored) {}
            uiHandler.post(() -> Toast.makeText(MainActivity.this, "Saved: " + out.getAbsolutePath(), Toast.LENGTH_LONG).show());
        } catch (Exception e) {
            uiHandler.post(() -> Toast.makeText(MainActivity.this, "Download error: " + e.getMessage(), Toast.LENGTH_LONG).show());
        }
    }

    private void copyTextToClipboard(String txt) {
        uiHandler.post(() -> {
            try {
                ClipboardManager cm = (ClipboardManager) getSystemService(Context.CLIPBOARD_SERVICE);
                if (cm != null) cm.setPrimaryClip(ClipData.newPlainText("SF2 Command", txt));
            } catch (Throwable ignored) {}
        });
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

    private class TermuxClipboardBridge {
        @JavascriptInterface
        public void copyText(String txt) {
            copyTextToClipboard(txt);
            uiHandler.post(() -> Toast.makeText(MainActivity.this, "Copied!", Toast.LENGTH_SHORT).show());
        }
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults);
        if (requestCode == REQ_TERMUX_PERM || requestCode == REQ_STORAGE_PERM) {
            checkPermissionsAndLaunch();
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
            checkPermissionsAndLaunch();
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
                HttpURLConnection c = (HttpURLConnection) new URL(SHUTDOWN_URL).openConnection();
                c.setConnectTimeout(500);
                c.setReadTimeout(500);
                c.getResponseCode();
                c.disconnect();
            } catch (Throwable ignored) {}
        }).start();
    }
}
