package pl.radarvod.tv;

import android.annotation.SuppressLint;
import android.app.Activity;
import android.content.ActivityNotFoundException;
import android.content.Intent;
import android.graphics.Color;
import android.net.Uri;
import android.os.Bundle;
import android.view.KeyEvent;
import android.view.View;
import android.webkit.CookieManager;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.Toast;

import java.util.HashMap;
import java.util.Map;

public class MainActivity extends Activity {
    private static final String START_URL = "https://radarvod.pl/?tv=1";
    private static final Map<String, String[]> PROVIDER_PACKAGES = new HashMap<>();

    static {
        PROVIDER_PACKAGES.put("prime_video", new String[]{"com.amazon.amazonvideo.livingroom", "com.amazon.avod.thirdpartyclient"});
        PROVIDER_PACKAGES.put("hbo_max", new String[]{"com.wbd.stream", "com.hbo.hbonow"});
        PROVIDER_PACKAGES.put("netflix", new String[]{"com.netflix.ninja", "com.netflix.mediaclient"});
        PROVIDER_PACKAGES.put("disney_plus", new String[]{"com.disney.disneyplus"});
        PROVIDER_PACKAGES.put("apple_tv", new String[]{"com.apple.atve.androidtv.appletv", "com.apple.atve.sony.appletv"});
        PROVIDER_PACKAGES.put("skyshowtime", new String[]{"com.skyshowtime.skyshowtime.google"});
        PROVIDER_PACKAGES.put("tvp_vod", new String[]{"pl.tvp.tvp_vod", "pl.tvp.vod"});
        PROVIDER_PACKAGES.put("canal_plus", new String[]{"com.canalplus.mycanal", "pl.canalplus.online"});
        PROVIDER_PACKAGES.put("player", new String[]{"pl.tvn.player.tv", "pl.tvn.player"});
        PROVIDER_PACKAGES.put("polsat_box_go", new String[]{"pl.cyfrowypolsat.cpgo"});
        PROVIDER_PACKAGES.put("cda_premium", new String[]{"pl.cda.tv", "pl.cda"});
        PROVIDER_PACKAGES.put("rakuten_tv", new String[]{"tv.wuaki.apptv", "tv.wuaki"});
        PROVIDER_PACKAGES.put("arte", new String[]{"tv.arte.plus7"});
        PROVIDER_PACKAGES.put("mubi", new String[]{"com.mubi"});
    }

    private WebView webView;
    private long lastBackPressMs = 0L;

    @SuppressLint({"SetJavaScriptEnabled", "AddJavascriptInterface"})
    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        getWindow().getDecorView().setBackgroundColor(Color.parseColor("#0c0c0e"));

        webView = new WebView(this);
        webView.setBackgroundColor(Color.parseColor("#0c0c0e"));
        webView.setFocusable(true);
        webView.setFocusableInTouchMode(true);
        webView.setLayerType(View.LAYER_TYPE_HARDWARE, null);

        WebSettings settings = webView.getSettings();
        settings.setJavaScriptEnabled(true);
        settings.setDomStorageEnabled(true);
        settings.setDatabaseEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_DEFAULT);
        settings.setMediaPlaybackRequiresUserGesture(false);
        settings.setUseWideViewPort(true);
        settings.setLoadWithOverviewMode(true);
        settings.setUserAgentString(settings.getUserAgentString() + " KadrAndroidTV/1.0");

        CookieManager cookieManager = CookieManager.getInstance();
        cookieManager.setAcceptCookie(true);
        cookieManager.setAcceptThirdPartyCookies(webView, true);

        webView.addJavascriptInterface(new TvBridge(this), "KadrTV");
        webView.setWebChromeClient(new WebChromeClient());
        webView.setWebViewClient(new KadrWebViewClient(this));

        setContentView(webView);
        webView.requestFocus();
        webView.loadUrl(START_URL);
    }

    @Override
    protected void onPause() {
        super.onPause();
        CookieManager.getInstance().flush();
    }

    @Override
    public boolean onKeyDown(int keyCode, KeyEvent event) {
        if (keyCode == KeyEvent.KEYCODE_BACK) {
            handleBackAction();
            return true;
        }
        return super.onKeyDown(keyCode, event);
    }

    private void handleBackAction() {
        if (webView == null) {
            finish();
            return;
        }
        webView.evaluateJavascript(
            "(function(){ return (window.kadrHandleBack && window.kadrHandleBack()) ? '1' : '0'; })()",
            value -> {
                if ("\"1\"".equals(value) || "1".equals(value)) {
                    return;
                }
                long now = System.currentTimeMillis();
                if (now - lastBackPressMs < 2000) {
                    finish();
                } else {
                    lastBackPressMs = now;
                    Toast.makeText(MainActivity.this, "Naciśnij ponownie Wstecz, aby wyjść", Toast.LENGTH_SHORT).show();
                }
            }
        );
    }

    private void launchExternal(String tvUrl, String fallbackWebUrl, String providerSlug) {
        runOnUiThread(() -> {
            // 1. Try Android TV intent:// URI directly (e.g. Prime Video / HBO Max deep links)
            if (tvUrl != null && tvUrl.startsWith("intent://")) {
                if (tryStartIntentUri(tvUrl, providerSlug)) {
                    return;
                }
            }

            // 2. Try direct URL targeted at installed Android TV provider package
            String targetUrl = (fallbackWebUrl != null && !fallbackWebUrl.isEmpty()) ? fallbackWebUrl : tvUrl;
            if (targetUrl != null && !targetUrl.isEmpty()) {
                String[] pkgs = PROVIDER_PACKAGES.get(providerSlug);
                if (pkgs != null) {
                    for (String pkg : pkgs) {
                        if (tryStartView(targetUrl, pkg)) {
                            return;
                        }
                    }
                }
                if (tryStartView(targetUrl, null)) {
                    return;
                }
            }

            Toast.makeText(MainActivity.this, "Nie znaleziono aplikacji do otwarcia tego filmu", Toast.LENGTH_SHORT).show();
        });
    }

    private boolean tryStartIntentUri(String intentUri, String providerSlug) {
        try {
            Intent parsed = Intent.parseUri(intentUri, Intent.URI_INTENT_SCHEME);
            parsed.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);

            // If intent has no explicit package (e.g. HBO Max universal link), try provider TV packages first
            if (parsed.getPackage() == null) {
                String[] pkgs = PROVIDER_PACKAGES.get(providerSlug);
                if (pkgs != null) {
                    for (String pkg : pkgs) {
                        try {
                            Intent targeted = new Intent(parsed);
                            targeted.setPackage(pkg);
                            startActivity(targeted);
                            return true;
                        } catch (ActivityNotFoundException ignored) {
                        }
                    }
                }
            }

            startActivity(parsed);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    private boolean tryStartView(String url, String packageName) {
        try {
            Intent intent = new Intent(Intent.ACTION_VIEW, Uri.parse(url));
            intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
            if (packageName != null) {
                intent.setPackage(packageName);
            }
            startActivity(intent);
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    public static class KadrWebViewClient extends WebViewClient {
        private final MainActivity activity;

        public KadrWebViewClient(MainActivity activity) {
            this.activity = activity;
        }

        @Override
        public boolean shouldOverrideUrlLoading(WebView view, WebResourceRequest request) {
            Uri uri = request.getUrl();
            if (uri == null) return false;
            String host = uri.getHost() != null ? uri.getHost().toLowerCase() : "";
            if (host.equals("radarvod.pl") || host.endsWith(".radarvod.pl")) {
                return false;
            }
            activity.launchExternal(uri.toString(), uri.toString(), "");
            return true;
        }

        @Override
        public void onPageFinished(WebView view, String url) {
            super.onPageFinished(view, url);
            CookieManager.getInstance().flush();
        }
    }

    public static class TvBridge {
        private final MainActivity activity;

        public TvBridge(MainActivity activity) {
            this.activity = activity;
        }

        @JavascriptInterface
        public void openExternal(String tvUrl, String fallbackWebUrl, String providerSlug) {
            activity.launchExternal(tvUrl, fallbackWebUrl, providerSlug != null ? providerSlug : "");
        }
    }
}
