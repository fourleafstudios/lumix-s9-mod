package io.wlxz.s9mod;

import android.app.Activity;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.util.Log;
import android.view.View;
import android.webkit.ConsoleMessage;
import android.webkit.JavascriptInterface;
import android.webkit.WebChromeClient;
import android.webkit.WebSettings;
import android.webkit.WebView;
import android.webkit.WebViewClient;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.BufferedReader;
import java.io.FileWriter;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;

/**
 * S9 Mod —— 把 dist_web/index.html 打进 assets 用 WebView 跑，另配一层原生
 * USB CDC-ACM 桥，让页面在手机上不再依赖 Chrome 的 WebUSB（安卓 Chrome 的
 * WebUSB 需要 oauth 授权 + 每次插拔重新授权，实测不可用）。
 *
 * 与页面约定的桥（window.NativeUsb）：
 *
 *   await NativeUsb.getDevices();          -> [{dev:1,name,vendorId,productId}]  空数组=没有设备
 *   await NativeUsb.connect(id);           -> true / 抛错（未授权时自动弹系统授权框）
 *   await NativeUsb.write(str, timeoutMs); -> true / 抛错（超时）
 *   await NativeUsb.readText(timeoutMs);   -> 读到的一整块文本（可能多行）或空串
 *   await NativeUsb.count();               -> 当前已连设备的在读缓冲字节数
 *   await NativeUsb.close();
 *   NativeUsb.status();                    -> {connected,dev,dropped,droppedReason}
 *
 * 所有方法都返回 Promise（页面里用 await），内部把工作丢到串口线程，
 * 用 window.__nativeResolve(id, ok, payload) 回灌结果。
 */
public class MainActivity extends Activity {

    private static final String TAG = "S9Mod";
    private static final String ACTION_USB_PERMISSION = "io.wlxz.s9mod.USB_PERMISSION";

    /** 相机两种 VID/PID：UMS 模式 04DA:2370，CDC 串口模式 04DA:FFFE */
    private static final int[] VENDOR_IDS = {0x04DA};
    private static final int[] PRODUCT_IDS = {0x2370, 0xFFFE};
    private static final int BAUD_DEFAULT = 115200;

    private UncaughtHandlerGuard guard;
    private WebView web;
    /** 首帧还没出来时盖在 WebView 上面的原生"正在启动"层；页面 load 完成就撤掉。 */
    private android.widget.FrameLayout root;
    private android.widget.TextView splash;
    /** 页面心跳：页面里 setInterval 每 3s 调一次 Bridge._alive()，连续 3 次没心跳视为页面死了。 */
    private volatile long lastHeartbeat = 0;
    private volatile boolean pageLoaded = false;
    /**
     * 页面在 N 毫秒内没发起任何连接、webViewClient 也没见过 onPageFinished，
     * 就认为 WebView 起了白屏（真机上常见的 vendor WebView 崩溃后静默重启），
     * 自动 reload 一次，最多 PAGE_WATCHDOG_MAX 次，之后弹原生错误页。
     */
    private static final long PAGE_WATCHDOG_MS = 12000;
    private static final int PAGE_WATCHDOG_MAX = 3;
    private int watchdogFired = 0;
    private final ExecutorService io = Executors.newSingleThreadExecutor();
    private final Handler ui = new Handler(Looper.getMainLooper());

    private volatile boolean connected = false;
    private volatile int devId = -1;
    private volatile int baud = BAUD_DEFAULT;
    private volatile boolean dropped = false;
    private volatile String droppedReason = "";

    /** 当前在读缓冲（\n 切行用的原始字节） */
    private final StringBuffer rx = new StringBuffer();

    // ---------------------------------------------------------------- lifecycle

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);

        /* 兜底：任何初始化异常都写进 crash.log 并在界面上显示，绝不让用户只看到"闪退"
           （无 adb 的场景下，这个文件是唯一能拿到的诊断信息）。 */
        guard = new UncaughtHandlerGuard();
        guard.install(this);

        try {
            bootWebView(savedInstanceState);
        } catch (Throwable t) {
            guard.record("onCreate", t);
            showFatal(t);
        }
    }

    /** 把启动流程单独拎出来，便于 try/catch 覆盖全部步骤。 */
    private void bootWebView(Bundle savedInstanceState) {
        WebView.setWebContentsDebuggingEnabled(true);
        reportRenderer("boot");

        /* provider 缺失/被停用时，new WebView() 会抛 RuntimeException:
           "Failed to create WebView instance" / "Missing WebView package"。
           这是真机"点开就闪退"的头号原因，必须先兜住——给一份能照做的引导页。 */
        try {
            web = new WebView(this);
        } catch (Throwable t) {
            guard.record("newWebView", t);
            showWebViewBroken(t);
            return;
        }
        web.setBackgroundColor(0xFF0B0F14);
        WebSettings s = web.getSettings();
        s.setJavaScriptEnabled(true);
        s.setDomStorageEnabled(true);
        s.setDatabaseEnabled(false);
        s.setAllowFileAccess(false);
        s.setAllowContentAccess(false);
        s.setAllowFileAccessFromFileURLs(false);
        s.setAllowUniversalAccessFromFileURLs(false);
        s.setCacheMode(WebSettings.LOAD_NO_CACHE);
        s.setMediaPlaybackRequiresUserGesture(true);
        s.setSupportZoom(true);
        s.setBuiltInZoomControls(true);
        s.setDisplayZoomControls(false);
        if (Build.VERSION.SDK_INT >= 26) {
            s.setSafeBrowsingEnabled(false); // 纯离线页面，不需要也不该联网核查
        }

        web.addJavascriptInterface(new Bridge(), "NativeUsb");

        /* 页面里的原生桥：只暴露给 file:///android_asset/ 这一份文档，
           外部 URL 一律拿不到 NativeUsb（防止误跳转到网页后仍能操作串口）。 */
        web.setWebViewClient(newCrashAwareClient());
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage cm) {
                Log.d(TAG, "console: " + cm.message() + " @" + cm.sourceId() + ":" + cm.lineNumber());
                return true;
            }
        });

        root = new android.widget.FrameLayout(this);
        root.setBackgroundColor(0xFF0B0F14);
        root.addView(web, new android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT));
        splash = buildSplash();
        root.addView(splash, new android.widget.FrameLayout.LayoutParams(
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                android.widget.FrameLayout.LayoutParams.MATCH_PARENT));
        setContentView(root);

        loadAsset();
        startPageWatchdog();

        try {
            registerPermissionReceiver(usbReceiver, new IntentFilter(ACTION_USB_PERMISSION));
        } catch (Throwable t) { Log.e(TAG, "registerReceiver permission failed", t); }
        android.content.IntentFilter detach = new IntentFilter();
        detach.addAction(android.hardware.usb.UsbManager.ACTION_USB_DEVICE_DETACHED);
        detach.addAction(android.hardware.usb.UsbManager.ACTION_USB_DEVICE_ATTACHED);
        try {
            registerPermissionReceiver(usbReceiver, detach);
        } catch (Throwable t) { Log.e(TAG, "registerReceiver detach failed", t); }

        guard.setLoaded();
    }

    // ------------------------------------------------- 渲染后端（设备差异对策）

    /**
     * 真机上 WebView 的差异比想象中大：同一份 assets/index.html，
     * 在系统 WebView 版本 100 上跑得好，换到厂商锁死的 92 就白屏。
     * 这类问题不是代码能修好的——内核老、或者被厂商改过。
     *
     * 对策不是换库（Crosswalk 早已停止维护，体积 +200MB，且不支持 ARM64 新机），
     * 而是**换一份能独立升级的内核**：WebViewUpdateService 允许一份 APK 选择
     * 系统里哪个 provider 来做渲染，只要那个 provider 存在且被启用。
     *
     * Chrome 装在手机上就是独立的 APK，它的 WebView provider 随应用商店更新，
     * 不受厂商 OTA 锁死。所以 chrome flavor 会：
     *   1) 启动前探测当前生效 provider 与候选 provider 的版本；
     *   2) 当前不是 Chrome 且 Chrome 版本更高、可用 -> 引导用户去
     *      开发者选项 → WebView 实现 切换（这一步需要用户手动，系统权限）；
     *   3) 全程把探测结果写进 diagnostics，失败时有据可查。
     */
    /**
     * 把渲染后端信息推给页面。
     *
     * 为什么要在页面里显示：设备差异（内核版本、厂商魔改、provider 被停用）
     * 是这类"套壳 App 闪退"的第一大来源，但用户说不清。让页面直接印出来，
     * 他截图发过来就够了，不用连电脑、不用找 logcat。
     */
    private void pushRendererToPage() {
        try {
            JSONObject o = new JSONObject();
            o.put("mode", webViewMode());
            o.put("provider", providerInfo());
            o.put("candidates", chromeInfo().replace("\n", " | "));
            o.put("sdk", Build.VERSION.SDK_INT);
            o.put("device", Build.MANUFACTURER + " " + Build.MODEL);
            final String js = "window.__rendererInfo=" + o.toString() + ";"
                    + "window.__rendererHook&&window.__rendererHook();";
            ui.post(() -> {
                try { web.evaluateJavascript(js, null); } catch (Throwable ignore) {}
            });
        } catch (Throwable ignore) {}
    }

    /** 从 manifest 的 meta-data 读本 flavor 期望的渲染模式。 */
    private String webViewMode() {
        try {
            android.content.pm.ApplicationInfo ai =
                    getPackageManager().getApplicationInfo(getPackageName(),
                            android.content.pm.PackageManager.GET_META_DATA);
            if (ai != null && ai.metaData != null) {
                String v = ai.metaData.getString("io.wlxz.s9mod.WEBVIEW_MODE");
                if (v != null) return v;
            }
        } catch (Throwable ignore) {}
        return "system";
    }

    /**
     * 实际生效的 WebView provider 包名与版本。
     *
     * Android 没有公开 API 直接读"当前 provider"，但 WebView.getCurrentWebViewPackage()
     * （API 26+）就是这个用途。返 null 说明当前根本没有可用 provider —— 这种情况下
     * WebView 构造会抛异常，正是真机"点开就闪退"的经典原因之一。
     */
    private String providerInfo() {
        try {
            if (Build.VERSION.SDK_INT >= 26) {
                android.content.pm.PackageInfo pi = android.webkit.WebView.getCurrentWebViewPackage();
                if (pi == null) return "null（无可用 WebView provider）";
                return pi.packageName + " " + pi.versionName + " (vc " + pi.getLongVersionCode() + ")";
            }
        } catch (Throwable t) {
            return "读取失败: " + t;
        }
        return "未知（API < 26）";
    }

    /**
     * Chrome 作为 provider 的可用性。装没装、版本号多少，都记下来。
     * 真正的切换要在系统设置里做（开发者选项 → WebView 实现），
     * 这里只负责"告诉他现状 + 把入口列出来"。
     */
    private String chromeInfo() {
        StringBuilder sb = new StringBuilder();
        String[] pkgs = {"com.android.chrome", "com.google.android.webview", "com.android.webview"};
        for (String p : pkgs) {
            try {
                android.content.pm.PackageInfo pi =
                        getPackageManager().getPackageInfo(p, 0);
                int enabled = getPackageManager().getApplicationEnabledSetting(p);
                sb.append(p).append(": ").append(pi.versionName)
                  .append(enabled == android.content.pm.PackageManager.COMPONENT_ENABLED_STATE_DISABLED
                          ? " [已停用]" : "")
                  .append("\n");
            } catch (Throwable t) {
                sb.append(p).append(": 未安装\n");
            }
        }
        return sb.toString();
    }

    /**
     * 启动前的 renderer 体检：把 provider 现状写进 crash.log 并 Log.d。
     * chrome flavor 发现当前 provider 为空时，直接给出可读的处置建议，
     * 而不是等到构造 WebView 抛异常再崩。
     */
    private void reportRenderer(String tag) {
        try {
            String cur = providerInfo();
            Log.d(TAG, "renderer[" + tag + "] mode=" + webViewMode() + " current=" + cur);
            guard.record("renderer-" + tag,
                    new RuntimeException("mode=" + webViewMode() + " current=" + cur
                            + "\ncandidates:\n" + chromeInfo()));
        } catch (Throwable ignore) {}
    }

    // ------------------------------------------------------- 启动外壳 / 自愈

    /**
     * 渲染进程回收（API 26+）的处理者。
     *
     * onRenderProcessGone 是 API 26 才有的回调，minSdk 是 21，直接 override 会被
     * javac 拒绝（找不到被覆盖的方法）。把它单独放进一个类，只在运行时
     * SDK_INT >= 26 时实例化：class 加载推后到那一刻，21–25 完全不会触碰
     * RenderProcessGoneDetail 这个类型，不会 NoClassDefFoundError。
     */
    private android.webkit.WebViewClient newCrashAwareClient() {
        if (Build.VERSION.SDK_INT >= 26) {
            return new CrashAwareClient();
        }
        return new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, String url) { return true; }
            @Override
            public void onPageFinished(WebView v, String url) { onPageReady(url); }
            @Override
            public void onReceivedError(WebView v, android.webkit.WebResourceRequest req,
                                        android.webkit.WebResourceError err) { onMainFrameError(req, err); }
        };
    }

    private void onPageReady(String url) {
        pageLoaded = true;
        lastHeartbeat = System.currentTimeMillis();
        hideSplash();
        Log.d(TAG, "page ready: " + url);
        try {
            web.evaluateJavascript("(window.__s9Ready===true)?'ready':'not-ready'", val ->
                    Log.d(TAG, "page self-check: " + val));
            /* 把渲染后端与 provider 版本交给页面，页面在体检表里显示一行。
               用户报障时这一行就是他复制粘贴的全部内容。 */
            pushRendererToPage();
        } catch (Throwable ignore) {}
    }

    private void onMainFrameError(android.webkit.WebResourceRequest req, Object err) {
        if (req != null && req.isForMainFrame()) {
            Log.e(TAG, "main frame error: " + err);
            scheduleRecovery("主文档加载失败");
        }
    }

    private class CrashAwareClient extends WebViewClient {
        @Override
        public boolean shouldOverrideUrlLoading(WebView v, String url) { return true; }
        @Override
        public void onPageFinished(WebView v, String url) { onPageReady(url); }
        @Override
        public void onReceivedError(WebView v, android.webkit.WebResourceRequest req,
                                    android.webkit.WebResourceError err) { onMainFrameError(req, err); }
        @Override
        public boolean onRenderProcessGone(WebView v, android.webkit.RenderProcessGoneDetail detail) {
            boolean crashed = detail != null && detail.didCrash();
            Log.e(TAG, "render process gone, crashed=" + crashed);
            scheduleRecovery(crashed ? "页面渲染进程崩溃" : "页面渲染进程被系统回收");
            return true; // 返回 true = 自己处理，不连累整个 Activity
        }
    }


    /** 首帧前的原生占位层：纯黑底 + 一行提示，比白屏更像"活着"。 */
    private android.widget.TextView buildSplash() {
        android.widget.TextView tv = new android.widget.TextView(this);
        tv.setText("S9 Mod 正在启动…");
        tv.setTextColor(0xFF2BD4A0);
        tv.setTextSize(15);
        tv.setGravity(android.view.Gravity.CENTER);
        tv.setBackgroundColor(0xFF0B0F14);
        return tv;
    }

    private void hideSplash() {
        ui.post(() -> {
            if (splash != null && splash.getParent() != null) {
                ((android.view.ViewGroup) splash.getParent()).removeView(splash);
                splash = null;
            }
        });
    }

    /** 统一走这里加载 assets，重试也走同一条路（避免两处参数不一致）。 */
    private void loadAsset() {
        pageLoaded = false;
        lastHeartbeat = System.currentTimeMillis();
        try {
            web.loadUrl("file:///android_asset/index.html");
            Log.d(TAG, "loadUrl assets/index.html");
        } catch (Throwable t) {
            guard.record("loadAsset", t);
            showFatal(t);
        }
    }

    /**
     * 页面复位：把 WebView 完全重建一遍再加载。
     *
     * 真机上的白屏有两种：页面 JS 抛异常把自己锁死（reload 能救），
     * 渲染进程被系统杀掉（reload 救不了，必须换一个 WebView 实例）。
     * 两种情况都用一个入口处理，重建次数封顶，超过就给原生错误页。
     */
    private void scheduleRecovery(final String reason) {
        ui.post(() -> {
            if (watchdogFired >= PAGE_WATCHDOG_MAX) {
                Log.e(TAG, "recovery exhausted: " + reason);
                showRecoverableError(reason);
                return;
            }
            watchdogFired++;
            Log.w(TAG, "recovery #" + watchdogFired + ": " + reason);
            pageLoaded = false;
            if (web != null) {
                try { web.stopLoading(); } catch (Throwable ignore) {}
                try { web.destroy(); } catch (Throwable ignore) {}
            }
            rebuildWebView();
        });
    }

    /** 彻底重建 WebView（渲染进程死掉之后只能这样做）。 */
    private void rebuildWebView() {
        try {
            if (root != null && web != null) root.removeView(web);
            web = new WebView(this);
            web.setBackgroundColor(0xFF0B0F14);
            WebSettings s = web.getSettings();
            s.setJavaScriptEnabled(true);
            s.setDomStorageEnabled(true);
            s.setAllowFileAccess(false);
            s.setAllowContentAccess(false);
            s.setAllowFileAccessFromFileURLs(false);
            s.setAllowUniversalAccessFromFileURLs(false);
            s.setCacheMode(WebSettings.LOAD_NO_CACHE);
            if (Build.VERSION.SDK_INT >= 26) s.setSafeBrowsingEnabled(false);
            web.addJavascriptInterface(new Bridge(), "NativeUsb");
            web.setWebViewClient(newCrashAwareClient());
            web.setWebChromeClient(new WebChromeClient() {
                @Override
                public boolean onConsoleMessage(ConsoleMessage cm) {
                    Log.d(TAG, "console: " + cm.message() + " @" + cm.sourceId() + ":" + cm.lineNumber());
                    return true;
                }
            });
            if (root != null) {
                root.addView(web, 0, new android.widget.FrameLayout.LayoutParams(
                        android.widget.FrameLayout.LayoutParams.MATCH_PARENT,
                        android.widget.FrameLayout.LayoutParams.MATCH_PARENT));
            }
            loadAsset();
        } catch (Throwable t) {
            guard.record("rebuildWebView", t);
            showRecoverableError(t.toString());
        }
    }

    /**
     * 启动看门狗：从这里开始计时，到时间还没有 onPageFinished 或页面心跳，
     * 说明这一版 WebView 起不来，直接复位重建。
     */
    private void startPageWatchdog() {
        ui.postDelayed(new Runnable() {
            @Override
            public void run() {
                long now = System.currentTimeMillis();
                boolean hung = !pageLoaded && (now - lastHeartbeat) > PAGE_WATCHDOG_MS;
                if (hung && watchdogFired < PAGE_WATCHDOG_MAX) {
                    scheduleRecovery("WebView 12s 内没有完成首帧");
                }
                ui.postDelayed(this, PAGE_WATCHDOG_MS);
            }
        }, PAGE_WATCHDOG_MS);
    }

    /** 自愈次数用尽后的原生错误页：给原因 + 一个"重试"按钮，而不是让用户对着黑屏猜。 */
    private void showRecoverableError(String reason) {
        android.widget.LinearLayout box = new android.widget.LinearLayout(this);
        box.setOrientation(android.widget.LinearLayout.VERTICAL);
        box.setBackgroundColor(0xFF0B0F14);
        box.setPadding(48, 120, 48, 48);

        android.widget.TextView tv = new android.widget.TextView(this);
        tv.setText("页面加载失败\n\n" + reason
                + "\n\n已自动重试 " + watchdogFired + " 次。\n"
                + "如果反复出现，请把这句话和下面的日志路径发给我。\n\n日志: " + crashLogPath());
        tv.setTextSize(13);
        tv.setTextColor(0xFFFF8080);
        tv.setTextIsSelectable(true);
        box.addView(tv);

        android.widget.Button btn = new android.widget.Button(this);
        btn.setText("重试");
        btn.setOnClickListener(v -> {
            watchdogFired = 0;
            setContentView(root != null ? root : web);
            rebuildWebView();
        });
        android.widget.LinearLayout.LayoutParams lp = new android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT,
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = 48;
        box.addView(btn, lp);

        setContentView(box);
    }

    /**
     * 注册 USB 相关广播接收器。
     *
     * API 33+ 起，注册非"仅系统广播"的接收器必须显式声明 exported 标志，
     * 否则 registerReceiver 抛 SecurityException 直接把进程带走 ——
     * 在 targetSdk 34 上表现就是"点开就闪退"。
     * ACTION_USB_PERMISSION 是我们自己 setPackage 发到自己的，必须 NOT_EXPORTED。
     */
    private void registerPermissionReceiver(BroadcastReceiver r, IntentFilter f) {
        if (android.os.Build.VERSION.SDK_INT >= 33) {
            final int notExported = 0x4; /* Context.RECEIVER_NOT_EXPORTED */
            registerReceiver(r, f, notExported);
        } else {
            registerReceiver(r, f);
        }
    }

    /**
     * WebView provider 缺失/被停用时的原生引导页。
     *
     * 这类故障在用户侧只有两种描述："点开就闪退" 或 "黑一下就没了"，
     * 但修法其实很短：装/启用一个 WebView 实现，或者在开发者选项里换一个。
     * 所以这里不画堆栈（堆栈对用户没用），直接给可照做的步骤 + 当前探测结果。
     */
    private void showWebViewBroken(Throwable t) {
        if (isFinishing()) return;
        android.widget.LinearLayout box = new android.widget.LinearLayout(this);
        box.setOrientation(android.widget.LinearLayout.VERTICAL);
        box.setBackgroundColor(0xFF0B0F14);
        box.setPadding(48, 96, 48, 48);

        android.widget.TextView tv = new android.widget.TextView(this);
        tv.setText("这台手机没有可用的 WebView 实现\n\n"
                + "本 App 的界面完全靠 WebView 渲染，所以它起不来。\n"
                + "这不是相机的问题，也不用重装本 App。\n\n"
                + "修法（任选一条，通常 30 秒）：\n"
                + "1. 打开应用商店，搜索并安装/更新「Android System WebView」\n"
                + "2. 若已安装：设置 → 应用 → Android System WebView → 启用\n"
                + "3. 装了 Chrome 的机器：设置 → 开发者选项 → WebView 实现 → 选 Chrome\n\n"
                + "当前探测结果：\n"
                + "provider = " + providerInfo() + "\n"
                + "候选：\n" + chromeInfo()
                + "\n异常：" + t.getClass().getSimpleName() + "\n"
                + "日志: " + crashLogPath());
        tv.setTextSize(13);
        tv.setTextColor(0xFFFF8080);
        tv.setTextIsSelectable(true);
        box.addView(tv);

        android.widget.Button btn = new android.widget.Button(this);
        btn.setText("我已处理，重试");
        btn.setOnClickListener(v -> {
            try { bootWebView(null); } catch (Throwable t2) { showWebViewBroken(t2); }
        });
        android.widget.LinearLayout.LayoutParams lp = new android.widget.LinearLayout.LayoutParams(
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT,
                android.widget.LinearLayout.LayoutParams.WRAP_CONTENT);
        lp.topMargin = 40;
        box.addView(btn, lp);

        setContentView(box);
    }

    /** 启动失败时把异常画到屏幕上，并留下 crash.log 的路径。 */
    private void showFatal(Throwable t) {
        java.io.StringWriter sw = new java.io.StringWriter();
        t.printStackTrace(new java.io.PrintWriter(sw));
        String trace = sw.toString();
        android.widget.TextView tv = new android.widget.TextView(this);
        tv.setText("启动失败\n\n" + t.toString() + "\n\n" + trace
                + "\n\n日志: " + crashLogPath());
        tv.setTextSize(11);
        tv.setTextColor(0xFFFF8080);
        tv.setBackgroundColor(0xFF0B0F14);
        tv.setPadding(32, 64, 32, 32);
        tv.setTextIsSelectable(true);
        setContentView(tv);
    }

    /**
     * 日志目录。
     *
     * 真机上 getExternalFilesDir(null) 有两个坑：
     *   1) release 包没声明 WRITE_EXTERNAL_STORAGE，某些系统版本直接返 null；
     *   2) 外部存储未挂载 / 被 scoped storage 拦时同样返 null。
     * 原来直接拼字符串会得到 "null/crash.log"，写日志静默失败——而写日志
     * 正是崩溃后唯一能带走的证据。这里一路兜底到内部 filesDir（永不为 null，
     * 不需要任何权限），保证一定有地方落盘。
     */
    private static java.io.File logDir(Context c) {
        java.io.File f = null;
        try { f = c.getExternalFilesDir(null); } catch (Throwable ignore) {}
        if (f == null) {
            try { f = new java.io.File(c.getFilesDir(), "logs"); } catch (Throwable ignore) {}
        }
        if (f == null) return null;
        try { if (!f.exists()) f.mkdirs(); } catch (Throwable ignore) {}
        return f;
    }

    private static java.io.FileWriter openLog(Context c, String name) {
        java.io.File d = logDir(c);
        if (d == null) return null;
        try {
            return new java.io.FileWriter(new java.io.File(d, name), true);
        } catch (Throwable ignore) { return null; }
    }

    private String crashLogPath() {
        java.io.File d = logDir(this);
        return d == null ? "(设备上没有可写目录)" : new java.io.File(d, "crash.log").getAbsolutePath();
    }

    @Override
    protected void onDestroy() {
        ui.removeCallbacksAndMessages(null); // 停掉看门狗，避免回调打到已销毁的 WebView
        try { unregisterReceiver(usbReceiver); } catch (Exception ignore) {}
        if (connected) io.execute(this::closeQuietly);
        io.shutdown();
        super.onDestroy();
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        /* 即使有 configChanges，个别系统仍会在特殊情况下重建 Activity。
           这里不保存 WebView 状态，靠页面自身的 sessionStorage 恢复；
           只记一个标记，方便日志区分"首启"和"重建"。 */
        out.putBoolean("s9.wasBuilt", true);
    }

    @Override
    public void onBackPressed() {
        // 返回键＝页面里的"回到顶部"，不退出，避免误触断电
        web.evaluateJavascript("window.scrollTo(0,0);true", null);
    }

    /** 未捕获异常兜底：写 crash.log + 保留系统默认处理（进程照常结束，但日志留下来了）。 */
    static class UncaughtHandlerGuard {
        private java.lang.Thread.UncaughtExceptionHandler prev;
        private android.content.Context ctx;
        private volatile boolean loaded = false;

        void install(android.content.Context c) {
            ctx = c.getApplicationContext();
            prev = Thread.getDefaultUncaughtExceptionHandler();
            Thread.setDefaultUncaughtExceptionHandler((t, e) -> {
                record("uncaught@" + t.getName() + (loaded ? "" : " (启动期)"), e);
                if (prev != null) prev.uncaughtException(t, e);
            });
        }

        void setLoaded() { loaded = true; }

        void record(String where, Throwable e) {
            try {
                java.io.StringWriter sw = new java.io.StringWriter();
                e.printStackTrace(new java.io.PrintWriter(sw));
                java.io.FileWriter w = openLog(ctx, "crash.log");
                if (w == null) { Log.e("S9Mod", "crash[" + where + "]: 无可用日志目录", e); return; }
                w.write("\n===== " + new java.util.Date() + " [" + where + "] =====\n");
                w.write(sw.toString());
                w.flush();
                w.close();
                Log.e("S9Mod", "crash[" + where + "]", e);
            } catch (Throwable ignore) {}
        }
    }

    // ------------------------------------------------------------------ bridge

    /** 页面侧调用的对象；每个方法都必须很快返回，重活丢到 io 线程。 */
    class Bridge {

        @JavascriptInterface
        public void _call(final String fn, final String arg, final String cbId) {
            io.execute(() -> {
                try {
                    Object out = dispatch(fn, arg);
                    reply(cbId, true, out);
                } catch (Throwable t) {
                    reply(cbId, false, t.getClass().getSimpleName() + ": " + t.getMessage());
                }
            });
        }

        /**
         * 页面心跳。页面里 setInterval 每 3s 调一次；这里只更新时间戳，
         * 不往 UI 线程丢任务（心跳太密，evaluateJavascript 会拖慢主线程）。
         */
        @JavascriptInterface
        public void _alive() {
            lastHeartbeat = System.currentTimeMillis();
        }

        /**
         * 页面诊断上报：页面把自己认为的关键状态（桥是否在、串口是否就绪、
         * 机型读到没有）序列化成一行给人看的文本，App 直接写进 crash.log。
         * 现场没有 adb 时，用户"关于/上报"按钮按一下就有日志可发。
         */
        @JavascriptInterface
        public void _diag(final String text) {
            try {
                java.io.FileWriter w = openLog(MainActivity.this, "crash.log");
                if (w == null) return;
                w.write("\n===== " + new java.util.Date() + " [page-diag] =====\n");
                w.write(text == null ? "(null)" : text);
                w.write("\n");
                w.flush();
                w.close();
                Log.d(TAG, "page-diag: " + text);
            } catch (Throwable ignore) {}
        }

        @JavascriptInterface
        public void _status(final String cbId) {
            io.execute(() -> reply(cbId, true, statusJson()));
        }

        @JavascriptInterface
        public void _list(final String cbId) {
            io.execute(() -> {
                String json = deviceListJson();
                Log.d(TAG, "deviceList: " + json);
                reply(cbId, true, json);
            });
        }

        /** 页面侧写/读/关：arg 形如 "write:<文本>" / "readText:<ms>" / "close:" */
        @JavascriptInterface
        public void _writeCall(final String arg, final String cbId) {
            final String payload = arg == null ? "" : arg;
            io.execute(() -> {
                try {
                    int c = payload.indexOf(':');
                    String fn = c < 0 ? payload : payload.substring(0, c);
                    String rest = c < 0 ? "" : payload.substring(c + 1);
                    Object out = dispatch(fn, rest);
                    reply(cbId, true, out);
                } catch (Throwable t) {
                    reply(cbId, false, t.getClass().getSimpleName() + ": " + t.getMessage());
                }
            });
        }

        @JavascriptInterface
        public void _open(final String arg, final String cbId) {
            // 授权可能需要弹窗，必须在 UI 线程发 requestPermission
            final int wantId;
            try { wantId = Integer.parseInt(arg); } catch (Exception e) { reply(cbId, false, "bad dev id"); return; }
            ui.post(() -> requestPermissionFor(wantId, cbId));
        }
    }

    private Object dispatch(String fn, String arg) throws Exception {
        switch (fn) {
            case "write": return doWrite(arg);
            case "readText": return doReadText(arg);
            case "count": return rx.length();
            case "close": { closeQuietly(); return true; }
            default: throw new IllegalArgumentException("unknown fn " + fn);
        }
    }

    private void reply(String cbId, boolean ok, Object payload) {
        String arg;
        if (payload == null) arg = "null";
        else if (payload instanceof Boolean || payload instanceof Number) arg = payload.toString();
        else arg = JSONObject.quote(String.valueOf(payload));
        final String js = "window.__nativeResolve && window.__nativeResolve("
                + JSONObject.quote(cbId) + "," + (ok ? "true" : "false") + "," + arg + ")";
        ui.post(() -> web.evaluateJavascript(js, null));
    }

    // ------------------------------------------------------------------ status

    private String statusJson() {
        JSONObject o = new JSONObject();
        try {
            o.put("connected", connected);
            o.put("dev", devId);
            o.put("baud", baud);
            o.put("bytes", rx.length());
            o.put("dropped", dropped);
            if (!droppedReason.isEmpty()) o.put("droppedReason", droppedReason);
        } catch (Exception ignore) {}
        return o.toString();
    }

    private android.hardware.usb.UsbManager um() {
        return (android.hardware.usb.UsbManager) getSystemService(Context.USB_SERVICE);
    }

    private static boolean wantVendor(int v) {
        for (int w : VENDOR_IDS) if (w == v) return true;
        return false;
    }

    private static boolean wantProduct(int p) {
        for (int w : PRODUCT_IDS) if (w == p) return true;
        return false;
    }

    private String deviceListJson() {
        JSONArray arr = new JSONArray();
        android.hardware.usb.UsbManager m = um();
        if (m == null) return arr.toString();
        java.util.Map<String, android.hardware.usb.UsbDevice> map = m.getDeviceList();
        for (android.hardware.usb.UsbDevice d : map.values()) {
            int vid = d.getVendorId(), pid = d.getProductId();
            boolean allowAll = false;
            try {
                allowAll = (getPackageManager().getApplicationInfo(getPackageName(), 0).flags
                        & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0;
            } catch (Exception ignore) {}
            if (!wantVendor(vid) || !(wantProduct(pid) || allowAll || isCdcAcm(d))) {
                // 仍然列出来，页面自己判断，但标明是否已知机型
            }
            JSONObject o = new JSONObject();
            try {
                o.put("dev", deviceKey(d));
                o.put("vid", vid);
                o.put("pid", pid);
                o.put("name", safeName(d));
                o.put("known", wantVendor(vid) && (wantProduct(pid) || allowAll));
                o.put("cdc", isCdcAcm(d));
                o.put("granted", m.hasPermission(d));
            } catch (Exception ignore) {}
            arr.put(o);
        }
        return arr.toString();
    }

    private static int deviceKey(android.hardware.usb.UsbDevice d) {
        return (d.getVendorId() << 16) | (d.getProductId() & 0xFFFF);
    }

    private static String safeName(android.hardware.usb.UsbDevice d) {
        try { return d.getProductName() == null ? "" : d.getProductName(); } catch (Exception e) { return ""; }
    }

    private static boolean isCdcAcm(android.hardware.usb.UsbDevice d) {
        for (int i = 0; i < d.getInterfaceCount(); i++) {
            android.hardware.usb.UsbInterface it = d.getInterface(i);
            if (it.getInterfaceClass() == 2 /* CDC_COMM */) return true;
            if (it.getInterfaceClass() == 10 /* CDC_DATA */) return true;
        }
        return false;
    }

    private android.hardware.usb.UsbDevice findByKey(int key) {
        android.hardware.usb.UsbManager m = um();
        if (m == null) return null;
        for (android.hardware.usb.UsbDevice d : m.getDeviceList().values()) {
            if (deviceKey(d) == key) return d;
        }
        return null;
    }

    // -------------------------------------------------------------- permission

    private void requestPermissionFor(int key, String cbId) {
        android.hardware.usb.UsbManager m = um();
        android.hardware.usb.UsbDevice d = findByKey(key);
        if (d == null) { reply(cbId, false, "no device 0x" + Integer.toHexString(key)); return; }
        if (m.hasPermission(d)) {
            try { openDevice(d); reply(cbId, true, true); }
            catch (Exception e) { reply(cbId, false, e.getClass().getSimpleName() + ": " + e.getMessage()); }
            return;
        }
        pendingCb = cbId;
        PendingIntent pi;
        Intent i = new Intent(ACTION_USB_PERMISSION);
        i.setPackage(getPackageName());
        if (Build.VERSION.SDK_INT >= 31) {
            pi = PendingIntent.getBroadcast(this, 0, i, PendingIntent.FLAG_IMMUTABLE | PendingIntent.FLAG_UPDATE_CURRENT);
        } else {
            pi = PendingIntent.getBroadcast(this, 0, i, PendingIntent.FLAG_UPDATE_CURRENT);
        }
        m.requestPermission(d, pi);
    }

    private String pendingCb = null;

    private final BroadcastReceiver usbReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context ctx, Intent intent) {
            String a = intent == null ? "" : intent.getAction();
            if (a == null) return;
            if (ACTION_USB_PERMISSION.equals(a)) {
                String cb = pendingCb;
                pendingCb = null;
                android.hardware.usb.UsbDevice d =
                        (android.hardware.usb.UsbDevice) intent.getParcelableExtra(android.hardware.usb.UsbManager.EXTRA_DEVICE);
                boolean granted = intent.getBooleanExtra(android.hardware.usb.UsbManager.EXTRA_PERMISSION_GRANTED, false);
                if (d == null) { if (cb != null) reply(cb, false, "no device in broadcast"); return; }
                if (!granted) { if (cb != null) reply(cb, false, "用户拒绝了 USB 授权"); return; }
                io.execute(() -> {
                    try {
                        openDevice(d);
                        if (cb != null) reply(cb, true, true);
                    } catch (Exception e) {
                        if (cb != null) reply(cb, false, e.getClass().getSimpleName() + ": " + e.getMessage());
                    }
                });
                return;
            }
            if (android.hardware.usb.UsbManager.ACTION_USB_DEVICE_DETACHED.equals(a)) {
                if (connected) {
                    dropped = true;
                    droppedReason = "USB 已拔出（相机断电/线松/被其它 App 抢占）";
                    closeQuietly();
                }
                return;
            }
            if (android.hardware.usb.UsbManager.ACTION_USB_DEVICE_ATTACHED.equals(a)) {
                dropped = false;
                droppedReason = "";
                return;
            }
        }
    };

    // ------------------------------------------------------------------- I/O

    private android.hardware.usb.UsbDeviceConnection conn;
    private android.hardware.usb.UsbEndpoint epIn, epOut;
    private FileWriter trace;

    private void traceLog(String s) {
        try {
            if (trace == null) { trace = openLog(this, "serial.log"); if (trace == null) return; }
            trace.write(System.currentTimeMillis() + " " + s + "\n");
            trace.flush();
        } catch (Exception ignore) {}
    }

    private void openDevice(android.hardware.usb.UsbDevice d) throws IOException {
        closeQuietly();
        android.hardware.usb.UsbManager m = um();
        android.hardware.usb.UsbDeviceConnection c = m.openDevice(d);
        if (c == null) throw new IOException("openDevice 返回 null（权限或设备已被占用）");

        // 找 CDC 数据接口（class 10）及其 bulk in/out
        android.hardware.usb.UsbInterface data = null, comm = null;
        android.hardware.usb.UsbEndpoint in = null, out = null;
        for (int i = 0; i < d.getInterfaceCount(); i++) {
            android.hardware.usb.UsbInterface it = d.getInterface(i);
            if (it.getInterfaceClass() == 10) data = it;
            if (it.getInterfaceClass() == 2) comm = it;
            for (int e = 0; e < it.getEndpointCount(); e++) {
                android.hardware.usb.UsbEndpoint ep = it.getEndpoint(e);
                if (ep.getType() == android.hardware.usb.UsbConstants.USB_ENDPOINT_XFER_BULK) {
                    if (ep.getDirection() == android.hardware.usb.UsbConstants.USB_DIR_IN) { if (in == null) in = ep; }
                    else { if (out == null) out = ep; }
                }
            }
        }
        if (in == null || out == null) {
            /* 到这一步说明设备在，但拿不到 CDC 端点。三种常见情形要分开报，
               否则用户只看到 "no session" 无从下手：
               a) 相机还在 UMS/服务模式（04DA:2370）——接口是 Mass Storage，没串口
               b) 相机已切串口（04DA:FFFE）但厂商接口 class 255，不是标准 10/2
               c) 接口被别的进程持有，claimInterface 空手 */
            StringBuilder shape = new StringBuilder();
            for (int q = 0; q < d.getInterfaceCount(); q++) {
                android.hardware.usb.UsbInterface it = d.getInterface(q);
                shape.append("if").append(q).append("=").append(it.getInterfaceClass())
                     .append("/").append(it.getInterfaceSubclass())
                     .append(" ep").append(it.getEndpointCount()).append(" ");
            }
            c.close();
            throw new IOException("设备 0x" + Integer.toHexString(deviceKey(d))
                    + " 没有 CDC bulk 端点。接口普查: " + shape
                    + "（期望 data if=10 + comm if=2；若 if=8 说明还在 U 盘/服务模式，"
                    + "先把相机切成串口模式再连）");
        }
        if (comm != null) c.claimInterface(comm, true);
        if (data != null) c.claimInterface(data, true);

        conn = c; epIn = in; epOut = out; devId = deviceKey(d); connected = true; dropped = false; droppedReason = "";
        rx.setLength(0);
        setControlLineState(true);
        setBaud(baud);
        traceLog("OPEN dev=" + d.getDeviceName() + " in=0x" + Integer.toHexString(in.getAddress())
                + " out=0x" + Integer.toHexString(out.getAddress()));
    }

    private void setControlLineState(boolean dtrRts) {
        if (conn == null) return;
        try {
            // CDC SET_CONTROL_LINE_STATE: DTR | RTS = 0x03
            conn.controlTransfer(0x21, 0x22, dtrRts ? 0x03 : 0x00, 0, new byte[0], 0, 50);
        } catch (Exception e) { traceLog("ctl-line: " + e); }
    }

    private void setBaud(int b) {
        if (conn == null) return;
        try {
            // CDC SET_LINE_CODING: dwDTERate, 1 stop, none parity, 8 data bits
            byte[] p = new byte[7];
            p[0] = (byte) (b & 0xFF);
            p[1] = (byte) ((b >> 8) & 0xFF);
            p[2] = (byte) ((b >> 16) & 0xFF);
            p[3] = (byte) ((b >> 24) & 0xFF);
            p[4] = 0; // 1 stop bit
            p[5] = 0; // no parity
            p[6] = 8; // 8 data bits
            conn.controlTransfer(0x21, 0x20, 0, 0, p, p.length, 50);
            baud = b;
        } catch (Exception e) { traceLog("set-baud: " + e); }
    }

    private Object doWrite(String s) throws IOException {
        if (!connected || conn == null || epOut == null) throw new IOException("串口未打开");
        byte[] buf = s.getBytes(StandardCharsets.US_ASCII);
        int off = 0;
        long deadline = System.currentTimeMillis() + 8000;
        while (off < buf.length) {
            int n = Math.min(64, buf.length - off);
            int sent = conn.bulkTransfer(epOut, buf, off, n, 3000);
            if (sent <= 0) {
                if (System.currentTimeMillis() > deadline) throw new IOException("写超时（EP " + n + " 字节）");
                try { Thread.sleep(5); } catch (InterruptedException ignore) {}
                continue;
            }
            off += sent;
        }
        traceLog("TX " + buf.length + "B");
        return true;
    }

    private Object doReadText(String rawTimeout) throws IOException {
        if (!connected || conn == null || epIn == null) throw new IOException("串口未打开");
        long timeout = 1500;
        try { timeout = Long.parseLong(rawTimeout); } catch (Exception ignore) {}
        long deadline = System.currentTimeMillis() + timeout;
        byte[] buf = new byte[256];
        while (System.currentTimeMillis() < deadline) {
            int n = conn.bulkTransfer(epIn, buf, 0, buf.length, 250);
            if (n > 0) {
                rx.append(new String(buf, 0, n, StandardCharsets.UTF_8));
                int nl = rx.indexOf("\n");
                if (nl >= 0) {
                    String head = rx.substring(0, nl);
                    String rest = rx.substring(nl + 1);
                    rx.setLength(0); rx.append(rest);
                    traceLog("RX " + n + "B -> line");
                    return head;
                }
            }
        }
        // 超时：把缓冲里剩下的当一块返回（它可能就是最后一行，不带换行）
        if (rx.length() > 0 && rx.length() >= 4096) {
            String all = rx.toString();
            rx.setLength(0);
            return all;
        }
        return "";
    }

    private void closeQuietly() {
        connected = false;
        try {
            if (conn != null) {
                setControlLineState(false);
                if (epIn != null) try { conn.releaseInterface(null); } catch (Exception ignore) {}
                conn.close();
            }
        } catch (Exception ignore) {}
        conn = null; epIn = null; epOut = null; devId = -1;
        rx.setLength(0);
        traceLog("CLOSE");
        try { if (trace != null) { trace.flush(); trace.close(); } } catch (Exception ignore) {}
        trace = null;
    }
}
