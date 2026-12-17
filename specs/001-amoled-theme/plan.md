# Implementation Plan: AMOLED Theme

**Date** 2026-12-17

**Spec** [Feature specification](spec.md)

## Summary

Add an AMOLED palette to the existing theme picker and isolate the pure-black layout and native color tokens to this palette.

## Technical Context

JavaScript and CSS embedded in the .NET 9 Windows application. The Zalo renderer persists its theme choice in localStorage. Existing Chromium smoke tests exercise the menu and can also run through the local Zalo renderer.

## Constitution Check

Reuse the theme picker and renderer style lifecycle. Keep settings compatible with existing versions and verify theme changes through the picker.

## Project Structure

- `Assets/menu.js` defines the palette and applies it to the Zalo renderer.
- `tools/menu-smoke.js` verifies background, message contrast roles, and preference behavior.
- [Research](research.md), [data model](data-model.md), [UI contract](contracts/appearance.md) and [quickstart](quickstart.md) define decisions and verification.
