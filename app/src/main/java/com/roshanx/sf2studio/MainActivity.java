package com.roshanx.sf2studio;

import android.Manifest;
import android.app.Activity;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.graphics.Color;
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
        root.setBackgroundColor(Color.parseColor("#090d16"));

        webView = new WebView(this);
        webView.setVisibility(View.GONE);
        webView.setBackgroundColor(Color.parseColor("#090d16"));
        configureWebView();
        root.addView(webView, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT));

        splashView = new LinearLayout(this);
        splashView.setOrientation(LinearLayout.VERTICAL);
        splashView.setGravity(Gravity.CENTER);
        splashView.setPadding(64, 64, 64, 64);
        splashView.setBackgroundColor(Color.parseColor("#090d16"));

        ImageView logoView = new ImageView(this);
        logoView.setImageResource(R.mipmap.ic_launcher);
        LinearLayout.LayoutParams logoLp = new LinearLayout.LayoutParams(240, 240);
        logoLp.bottomMargin = 28;
        splashView.addView(logoView, logoLp);

        TextView title = new TextView(this);
        title.setText("SF2 All-in-One Studio V3.2 Pro");
        title.setTextColor(Color.WHITE);
        title.setTextSize(20f);
        title.setGravity(Gravity.CENTER);
        splashView.addView(title);

        TextView badge = new TextView(this);
        badge.setText("Standalone Edition (Embedded Python — No Termux)");
        badge.setTextColor(Color.parseColor("#38bdf8"));
        badge.setTextSize(12.5f);
        badge.setGravity(Gravity.CENTER);
        badge.setPadding(0, 8, 0, 32);
        splashView.addView(badge);

        progressBar = new ProgressBar(this);
        splashView.addView(progressBar);

        statusText = new TextView(this);
        statusText.setText("Starting embedded Python engine...");
        statusText.setTextColor(Color.parseColor("#34d399"));
        statusText.setTextSize(14f);
        statusText.setGravity(Gravity.CENTER);
        statusText.setPadding(0, 24, 0, 8);
        splashView.addView(statusText);

        subText = new TextView(this);
        subText.setText("Pehli baar open hone mein 5-10 second lag sakte hain.");
        subText.setTextColor(Color.parseColor("#94a3b8"));
        subText.setTextSize(12f);
        subText.setGravity(Gravity.CENTER);
        splashView.addView(subText);

        permBtn = new Button(this);
        permBtn.setText("Allow All Files Access (/sdcard/SF2)");
        permBtn.setVisibility(View.GONE);
        permBtn.setOnClickListener(v -> requestStoragePermission());
        splashView.addView(permBtn);

        retryBtn = new Button(this);
        retryBtn.setText("Retry Launch");
        retryBtn.setVisibility(View.GONE);
        retryBtn.setOnClickListener(v -> startEmbeddedStudio());
        splashView.addView(retryBtn);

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
                int port = entry.callAttr("start_server", 8080).toInt();
                activePort = port;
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
            } catch (Throwable ignored) {}
        }).start();
    }
}
