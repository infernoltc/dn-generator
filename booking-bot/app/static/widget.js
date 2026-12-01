/* CitaFox: кнопка чата для сайта клиента. Подключение: <script src=".../widget.js?b=SLUG" async></script> */
(function () {
  if (window.__citabot) return; window.__citabot = true;
  var url = "__CHAT_URL__";
  var btn = document.createElement("button");
  btn.setAttribute("aria-label", "Chat");
  btn.innerHTML = "💬";
  btn.style.cssText = "position:fixed;right:20px;bottom:20px;width:60px;height:60px;border-radius:50%;border:0;" +
    "background:#1463c4;color:#fff;font-size:28px;cursor:pointer;box-shadow:0 6px 20px rgba(0,0,0,.25);z-index:2147483000";
  var frame = null;
  btn.onclick = function () {
    if (!frame) {
      frame = document.createElement("iframe");
      frame.src = url; frame.title = "Chat";
      var small = window.innerWidth < 500;
      frame.style.cssText = "position:fixed;z-index:2147483000;border:0;border-radius:" + (small ? "0" : "16px") + ";" +
        "box-shadow:0 10px 40px rgba(0,0,0,.25);background:#fff;" +
        (small ? "inset:0;width:100%;height:100%;" : "right:20px;bottom:90px;width:380px;height:600px;max-height:calc(100vh - 110px);");
      document.body.appendChild(frame);
      if (small) { btn.style.zIndex = "2147483001"; }
      btn.innerHTML = "✕";
    } else {
      var hidden = frame.style.display === "none";
      frame.style.display = hidden ? "block" : "none";
      btn.innerHTML = hidden ? "✕" : "💬";
    }
  };
  if (document.body) document.body.appendChild(btn);
  else document.addEventListener("DOMContentLoaded", function () { document.body.appendChild(btn); });
})();
