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

        web = new WebView(this);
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
        web.setWebViewClient(new WebViewClient() {
            @Override
            public boolean shouldOverrideUrlLoading(WebView v, String url) {
                return true; // 页面里没有外部跳转，一律拦掉
            }
        });
        web.setWebChromeClient(new WebChromeClient() {
            @Override
            public boolean onConsoleMessage(ConsoleMessage cm) {
                Log.d(TAG, "console: " + cm.message() + " @" + cm.sourceId() + ":" + cm.lineNumber());
                return true;
            }
        });

        setContentView(web);
        web.loadUrl("file:///android_asset/index.html");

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

    private String crashLogPath() {
        try {
            return getExternalFilesDir(null) + "/crash.log";
        } catch (Throwable t) {
            return "(不可写)";
        }
    }

    @Override
    protected void onDestroy() {
        try { unregisterReceiver(usbReceiver); } catch (Exception ignore) {}
        if (connected) io.execute(this::closeQuietly);
        io.shutdown();
        super.onDestroy();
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
                java.io.File dir = ctx.getExternalFilesDir(null);
                java.io.FileWriter w = new java.io.FileWriter(new java.io.File(dir, "crash.log"), true);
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

        @JavascriptInterface
        public void _status(final String cbId) {
            io.execute(() -> reply(cbId, true, statusJson()));
        }

        @JavascriptInterface
        public void _list(final String cbId) {
            io.execute(() -> reply(cbId, true, deviceListJson()));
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
            if (trace == null) trace = new FileWriter(getExternalFilesDir(null) + "/serial.log", true);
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
            c.close();
            throw new IOException("没有可用的 bulk in/out 端点（这个设备不是 CDC-ACM 串口模式）");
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
