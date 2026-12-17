# Research

## Pure-black backdrop

Discord's Onyx uses true black as a dedicated appearance option. Use `#000000` for the chat canvas. [Discord Onyx](https://discord.com/blog/improving-mobile-with-squircles-styles-and-spacing)

OLED KDE uses pure black for backgrounds and elevated charcoal for controls and hover states. Use distinct dark levels for chat bubbles, selected rows, and embedded ZaloDesk menus. [OLED KDE palette](https://github.com/prinny/oled-kde#colors-and-customization)

## Renderer integration

Zalo exposes native CSS variables for foreground and menu surfaces. Existing ZaloDesk styles already apply palette colors to message frames. Reuse both paths and add selectors observed on the current renderer for the conversation list, top bar, and composer.

The first screenshot showed the chat and conversation list merging into a single black area. Separate the list with a near-black surface and a subtle divider. Align title, search and composer surfaces. Use two neutral shades for messages and keep native bubble geometry. Reserve blue-gray for the selected conversation.
