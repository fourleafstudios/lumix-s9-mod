(function(){
  var G = (typeof window !== "undefined") ? window.NativeUsb : null;
  window.__s9ShimSeen = true;
  if (!G || !G._call) {
    /* 桌面浏览器没有这个桥：记录一下就走。app 里如果看到这条，说明
       addJavascriptInterface 没生效（或者这个脚本跑在了注入之前）。 */
    window.__s9ShimSkip = !G ? "no NativeUsb" : "NativeUsb has no _call";
    try { console.log("[android] native_serial 跳过: " + window.__s9ShimSkip); } catch (e) {}
    return;
  }

  var seq = 0, pending = {};

  window.__nativeResolve = function(id, ok, payload){
    var p = pending[id];
    if (!p) return;
    delete pending[id];
    if (ok) p.res(payload); else p.rej(new Error(String(payload)));
  };

  function req(method, arg, timeoutMs){
    return new Promise(function(res, rej){
      var id = "n" + (++seq);
      var timer = setTimeout(function(){
        if (pending[id]){ delete pending[id]; rej(new Error(method + " 超时")); }
      }, timeoutMs || 15000);
      pending[id] = {
        res: function(v){ clearTimeout(timer); res(v); },
        rej: function(e){ clearTimeout(timer); rej(e); }
      };
      try { G[method](arg == null ? "" : String(arg), id); }
      catch (e){ clearTimeout(timer); delete pending[id]; rej(e); }
    });
  }

  function readCall(kind, payload, timeoutMs){
    return req("_writeCall", kind + ":" + (payload == null ? "" : String(payload)), timeoutMs);
  }

  function parseList(s){
    try { var v = JSON.parse(String(s)); return Array.isArray(v) ? v : []; }
    catch (e){ return []; }
  }

  function toPort(d){
    return {
      __androidNative: true,
      __dev: d.dev,
      getInfo: function(){ return { usbVendorId: d.vid, usbProductId: d.pid }; },
      open: function(){ return req("_open", String(d.dev), 60000).then(function(){ return true; }); },
      close: function(){ return readCall("close", "", 8000); },
      write: function(s){ return readCall("write", s, 15000); },
      pollText: function(ms){
        var t = ms || 900;
        return readCall("readText", t, t + 9000).then(function(v){ return v == null ? "" : String(v); });
      },
      /* 页面里的 setSignals 在原生侧已由 Java 做掉（SET_CONTROL_LINE_STATE），
         这里只回 true 免得页面报警。 */
      setSignals: function(){ return Promise.resolve(true); },
      addEventListener: function(){}, removeEventListener: function(){}
    };
  }

  var serialObj = {
    __androidBridge: true,

    getPorts: function(){
      return req("_list", "", 9000).then(function(s){ return parseList(s).map(toPort); });
    },

    requestPort: function(){
      return this.getPorts().then(function(ports){
        for (var i = 0; i < ports.length; i++){
          var info = ports[i].getInfo();
          if (info.usbVendorId === 0x04DA &&
              (info.usbProductId === 0x2370 || info.usbProductId === 0xFFFE)) return ports[i];
        }
        if (ports.length) return ports[0];
        throw new Error("没识别到相机：确认 OTG 已接、相机在 U 盘模式或串口模式、且没被别的 App 占用");
      });
    },

    addEventListener: function(){},
    removeEventListener: function(){}
  };

  /* 不能直接赋值：navigator 上的 serial 在某些 WebView/Chrome 版本里是只读 accessor，
     window.navigator.serial = x 会静默失败（非严格模式下不报错），页面就以为没有桥。
     依次尝试 Object.defineProperty -> 直接赋值 -> 挂到 window.__serialFallback。 */
  var installed = false;
  try {
    Object.defineProperty(window.navigator, "serial", {
      value: serialObj, configurable: true, writable: true, enumerable: true
    });
    installed = window.navigator.serial === serialObj;
  } catch (e) {}
  if (!installed) {
    try { window.navigator.serial = serialObj; installed = window.navigator.serial === serialObj; } catch (e) {}
  }
  if (!installed) {
    window.__serialFallback = serialObj;
    try { console.warn("[android] navigator.serial 不可写，已退回 window.__serialFallback"); } catch (e) {}
  }

  /* 显式标记：页面用它判断桥是否真的装好了，比检查 navigator.serial.__androidBridge
     更可靠（某些 WebView 版本会给 navigator.serial 套 getter，赋值时静默失败）。 */
  window.__s9SerialShim = true;
  try { console.log("[android] navigator.serial 已由原生 USB host 桥接管 shim=" + window.__s9SerialShim); } catch (e) {}
})();
