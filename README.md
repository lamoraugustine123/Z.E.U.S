Redesign the Zeus app UI to feel polished, clear, and cohesive while preserving all existing features and behavior. This is a visual and layout redesign: do not delete, disable, or simplify any existing functionality, data, actions, or screens. Keep existing integrations, handlers, state, and routes working.

TARGET LAYOUT

App shell
- Fill the viewport with a fixed background scene behind the UI. Keep the main shell a full-height flex column.
- Header left: ZEUS logo and “Zenith Engine Unified Synthesis” subtitle.
- Header center: Chat, Model, Status, Images, Voice, and Focus controls.
- Header right: live reactor status, Galaxy, Recent, and Settings controls.
- Voice remains a mood toggle, not a view. Focus toggles between dashboard and focus mode.

Dashboard
- Use three columns: 280px left, flexible center, and a 540px right panel when open.
- Left column: active model’s NeuralCore, chat area, optional queue badge, Galaxy notes map, and message input.
- Center column: Reactor, connected to the existing reactor state and audio level.
- Right panel: show content based on the selected view—Images, System Status, Model details, or Galaxy notes stream—with a close button.
- Preserve the Recent Conversations popup and Godzilla note modal as overlays.

Focus mode
- Replace the dashboard columns with a full-width view.
- Add a header with a “← Dashboard” button and the current view title.
- Chat should show the existing message list, queue badge when needed, thinking indicator, and the same input.
- Model, Status, and Images should show their existing content in a full-width layout.
- Header navigation should switch focused views. The Focus button and Dashboard button should return to the dashboard.
- Sending messages or selecting conversations must not unexpectedly exit focus mode.

IMPLEMENTATION REQUIREMENTS
- First inspect the existing code. Reuse its components, state, handlers, and styling conventions wherever possible.
- If a named component does not exist, adapt the existing equivalent instead of removing functionality.
- Preserve all existing controls and features, including permission prompts, cancellation, message queuing, image generation and library actions, model information, status details, settings, and conversation history.
- Keep keyboard behavior working, including Enter to send or queue a message and the existing cancel action while processing.
- Persist view mode and focused view in local storage using `zeus-view-mode` and `zeus-focus-view`.
- Make the layout responsive and keep scrollable content usable at different window sizes.
- Use real app data and existing functionality; do not replace them with placeholders.

Before finishing, compare the redesign with the existing app and confirm every existing feature and action is still present. Summarize the files changed and the functionality preserved.