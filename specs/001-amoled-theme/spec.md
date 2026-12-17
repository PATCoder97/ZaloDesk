# Feature Specification: AMOLED Theme

**Created** 2026-12-17

**Status** Implemented

## User Scenarios & Testing

### User Story 1 - Apply AMOLED (Priority: P1)

A ZaloDesk user selects AMOLED in the appearance picker and immediately sees a pure-black chat canvas, a near-black conversation list, readable controls and distinct incoming and outgoing messages.

**Independent Test** Open the appearance picker and choose AMOLED with a chat open. Inspect the canvas, list, composer and two message directions in the renderer.

1. Given Zalo is using a light or dark native theme, when the user chooses AMOLED, then the main backdrop is pure black and the text remains readable.
2. Given AMOLED is active, when the user reloads the renderer, then AMOLED is automatically reapplied.

### User Story 2 - Switch themes (Priority: P2)

A user can switch from AMOLED to Midnight or Theo Zalo in the same picker.

**Independent Test** Switch from AMOLED to Midnight, then to Theo Zalo. Confirm that the corresponding colors are restored each time.

### Edge Cases

- The picker still opens without a selected conversation.
- Chat wallpaper and native theme settings reappear when the user switches back to Theo Zalo.
- Chat images, stickers and video keep their original colors.

## Requirements

### Functional Requirements

- **FR-001** Offer AMOLED as a separate selectable theme with a preview.
- **FR-002** Use pure black for the main chat backdrop and separate the conversation list with a near-black surface. Use distinct dark surfaces and light foreground colors for messages and controls.
- **FR-003** Save and restore the user's choice through the existing theme preference.
- **FR-004** Remove the AMOLED overrides when the user chooses another theme.

### Key Entities

- **Theme preference** selects an existing palette or AMOLED through the appearance picker.

## Success Criteria

### Measurable Outcomes

- **SC-001** Main chat resolves to RGB 0, 0, 0 and the conversation list to RGB 8, 8, 8 while AMOLED is active.
- **SC-002** The appearance picker shows AMOLED as selected after reopening and retains the choice after the renderer reloads.
- **SC-003** Incoming bubbles, outgoing bubbles and selected conversation rows can be distinguished visually. Primary and secondary text meet a 4.5:1 contrast ratio on their AMOLED surfaces.

## Assumptions

- AMOLED themes the Zalo chat renderer and its ZaloDesk menus. The Windows launcher and native title bar keep their own appearance.
