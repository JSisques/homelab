#!/bin/sh
# Removes the "No valid subscription" notice from the Proxmox web and mobile
# interfaces (ADR-0015). Installed by host.yaml and run by an apt hook after
# every package change, since upgrading proxmox-widget-toolkit or
# pve-yew-mobile-gui restores the notice. Prints one line per file it patches,
# and nothing when there is nothing to patch.
set -eu

web_js=/usr/share/javascript/proxmox-widget-toolkit/proxmoxlib.js
if [ -s "$web_js" ] && ! grep -q NoMoreNagging "$web_js"; then
  echo "Patched the subscription notice in $web_js"
  # The check reads `data.status.toLowerCase() !== 'active'`; it becomes
  # `== 'NoMoreNagging'`, which is never true.
  sed -i -e '/data\.status/ s/!//' -e '/data\.status/ s/active/NoMoreNagging/' "$web_js"
fi

mobile_tpl=/usr/share/pve-yew-mobile-gui/index.html.tpl
if [ -s "$mobile_tpl" ] && ! grep -q NoMoreNagging "$mobile_tpl"; then
  echo "Patched the subscription notice in $mobile_tpl"
  # Gives every node a subscription level, so the mobile interface shows no
  # notice.
  sed -i '/<head>/r /dev/stdin' "$mobile_tpl" <<'HTML'
  <script>
    // NoMoreNagging
    const nativeFetch = window.fetch.bind(window);
    window.fetch = async (...args) => {
      const res = await nativeFetch(...args);
      const path = new URL(String(args[0]?.url ?? args[0]), location.href).pathname;
      if (!['/api2/json/nodes', '/api2/extjs/nodes'].includes(path)) return res;
      const body = await res.clone().json().catch(() => null);
      if (!Array.isArray(body?.data)) return res;
      body.data.forEach((node) => { if (!node.level) node.level = 'NoMoreNagging'; });
      return new Response(JSON.stringify(body), { status: res.status, headers: res.headers });
    };
  </script>
HTML
fi
