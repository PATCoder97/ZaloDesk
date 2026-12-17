# Quickstart

1. Build ZaloDesk with `dotnet build ZaloDesk.csproj -c Release`.
2. Open ZaloDesk in a connected Zalo renderer and select **Giao diện → AMOLED**.
3. Inspect the black chat canvas and near-black conversation list. Check that incoming and outgoing bubbles use two neutral charcoal shades and retain their native shape. The selected row uses a blue-gray background.
4. Run `py tools/cdp_eval.py tools/menu-smoke.js` against a connected renderer containing the new code.
5. Reopen the picker and verify the selected tile. Switch to **Midnight**, then **Theo Zalo**, and verify the native styling returns.
